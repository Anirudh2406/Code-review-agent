"""Autonomous refinement loop for iterative code review improvement.

Runs the review pipeline, evaluates review quality across dimensions,
and re-runs focused LLM reviews on weak dimensions until the quality
score meets a configurable threshold or max iterations are exhausted.

Pipeline stages:
    1. Decomposer  — analyzes source to identify relevant review dimensions
    2. Coder       — runs the full review pipeline (AST + static + LLM + synth)
    3. Evaluator   — scores review quality per dimension and overall (1-10,000)
    4. Planner     — identifies weak dimensions, builds focused re-review plan
    5. Loop        — re-runs LLM with focused prompts, merges, re-evaluates

Every stage returns a schema-validated Pydantic model
(see ``schemas.agent_outputs``).  If validation fails the output is
retried once via ``schemas.validation.validate_with_retry``.
"""

from __future__ import annotations

import ast
import json
import logging
import os
import time
from pathlib import Path

from ..agent.graph import review_file, review_file_no_llm
from ..agent.nodes.synthesizer import _deduplicate
from ..models.findings import (
    Finding,
    FindingCategory,
    FindingSource,
    Location,
    Severity,
)
from ..models.report import ReviewReport
from ..schemas.agent_outputs import (
    DimensionScore,
    EvaluationResult,
    GeneratedCode,
    ImplementationPlan,
    RequirementExtraction,
)
from ..schemas.validation import validate_with_retry

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

_DIM_TO_CATEGORY: dict[str, FindingCategory] = {
    "security": FindingCategory.SECURITY,
    "logic": FindingCategory.LOGIC_BUG,
    "error_handling": FindingCategory.ERROR_HANDLING,
    "concurrency": FindingCategory.CONCURRENCY,
    "performance": FindingCategory.PERFORMANCE,
    "type_safety": FindingCategory.TYPE_SAFETY,
}

_FOCUSED_PROMPTS: dict[str, str] = {
    "security": (
        "Focus your analysis EXCLUSIVELY on security vulnerabilities:\n"
        "- SQL/command/code injection (f-strings in queries, os.system, eval, exec)\n"
        "- Path traversal (unsanitized file paths from user input)\n"
        "- SSRF (unvalidated URLs passed to HTTP clients)\n"
        "- Unsafe deserialization (pickle, yaml.load, marshal)\n"
        "- Hardcoded secrets, weak crypto, timing attacks\n"
        "- Information leakage (tracebacks, env vars, debug endpoints)\n"
        "Report EVERY security issue, even low-severity ones."
    ),
    "concurrency": (
        "Focus your analysis EXCLUSIVELY on concurrency and thread safety:\n"
        "- Race conditions (shared mutable state without locks)\n"
        "- Deadlocks (inconsistent lock ordering, nested locks)\n"
        "- Thread-unsafe operations (check-then-act, non-atomic updates)\n"
        "- Async bugs (blocking calls in async, missing await, lost tasks)\n"
        "- Signal handling issues (non-thread-safe flags)\n"
        "Report EVERY concurrency issue."
    ),
    "error_handling": (
        "Focus your analysis EXCLUSIVELY on error handling:\n"
        "- Missing exception handling for operations that can raise\n"
        "- Wrong exception types (catching ValueError when KeyError is raised)\n"
        "- Swallowed exceptions (bare except, except: pass)\n"
        "- Resource leaks (files/sockets not closed on error)\n"
        "- Context manager misuse (__exit__ returning True)\n"
        "- Return in finally (silently swallows exceptions)\n"
        "Report EVERY error handling issue."
    ),
    "logic": (
        "Focus your analysis EXCLUSIVELY on logic correctness:\n"
        "- Off-by-one errors in loops, slices, ranges\n"
        "- Wrong boolean operators (or vs and, < vs <=)\n"
        "- Mutable default arguments, shared mutable state\n"
        "- None propagation (implicit None returns, unguarded access)\n"
        "- Scope bugs (late-binding closures, global vs local)\n"
        "- Edge cases (empty inputs, zero values, single elements)\n"
        "Report EVERY logic bug."
    ),
    "performance": (
        "Focus your analysis EXCLUSIVELY on performance:\n"
        "- Algorithmic inefficiency (O(n^2) where O(n) suffices)\n"
        "- Unnecessary allocations, copies, or repeated computation\n"
        "- Blocking operations in hot paths\n"
        "Report EVERY performance issue."
    ),
    "type_safety": (
        "Focus your analysis EXCLUSIVELY on type safety:\n"
        "- Potential None dereferences\n"
        "- Type confusion (str vs bytes, int vs float)\n"
        "- Unsafe type coercion or casting\n"
        "- Missing type guards before operations\n"
        "Report EVERY type safety issue."
    ),
}


# ---------------------------------------------------------------------------
# Stage 1: Decomposer → RequirementExtraction
# ---------------------------------------------------------------------------

def decompose(source: str) -> RequirementExtraction:
    """Analyze source code to determine which review dimensions are relevant.

    Uses lightweight AST and string inspection to detect patterns that
    indicate certain classes of bugs are possible in this code.

    Returns a validated ``RequirementExtraction`` model.
    """
    relevant: set[str] = {"logic"}

    try:
        tree = ast.parse(source)
    except SyntaxError:
        return validate_with_retry(
            RequirementExtraction,
            {"relevant_dimensions": sorted(relevant), "source_patterns": {}},
            context="decompose",
        )

    source_lower = source.lower()

    _SEC_MODULES = ("os", "subprocess", "pickle", "yaml", "marshal",
                    "requests", "urllib", "socket", "shutil")
    _SEC_CALLS = ("eval(", "exec(", "__import__(", "system(", "popen(")
    has_sec_modules = any(m in source_lower for m in _SEC_MODULES)
    has_sec_calls = any(c in source_lower for c in _SEC_CALLS)
    if has_sec_modules or has_sec_calls:
        relevant.add("security")

    _CONC_MODULES = ("threading", "multiprocessing", "asyncio", "concurrent")
    has_conc_modules = any(m in source_lower for m in _CONC_MODULES)
    has_async = False
    if has_conc_modules:
        relevant.add("concurrency")
    for node in ast.walk(tree):
        if isinstance(node, (ast.AsyncFunctionDef, ast.AsyncFor, ast.AsyncWith)):
            relevant.add("concurrency")
            has_async = True
            break

    has_try_except = False
    for node in ast.walk(tree):
        if isinstance(node, (ast.Try, ast.ExceptHandler, ast.Raise)):
            relevant.add("error_handling")
            has_try_except = True
            break

    has_nested_loops = False
    for node in ast.walk(tree):
        if isinstance(node, (ast.For, ast.While)):
            for child in ast.walk(node):
                if child is not node and isinstance(child, (ast.For, ast.While)):
                    relevant.add("performance")
                    has_nested_loops = True
                    break

    has_type_patterns = (
        "none" in source_lower
        or "type(" in source_lower
        or "isinstance(" in source_lower
    )
    if has_type_patterns:
        relevant.add("type_safety")

    patterns = {
        "has_security_modules": has_sec_modules,
        "has_security_calls": has_sec_calls,
        "has_concurrency_modules": has_conc_modules,
        "has_async_constructs": has_async,
        "has_exception_handling": has_try_except,
        "has_nested_loops": has_nested_loops,
        "has_type_patterns": has_type_patterns,
    }

    return validate_with_retry(
        RequirementExtraction,
        {"relevant_dimensions": sorted(relevant), "source_patterns": patterns},
        context="decompose",
    )


# ---------------------------------------------------------------------------
# Stage 2: Evaluator → EvaluationResult
# ---------------------------------------------------------------------------

def evaluate(
    report: ReviewReport,
    relevant_dimensions: list[str],
    threshold: int = 8500,
) -> EvaluationResult:
    """Score the review across dimensions.

    Per-dimension score (0-100)::

        finding_weight    = min(50, count * 15)   — up to 50 for 3+ findings
        confidence_weight = avg_confidence * 30   — up to 30
        quality_weight    = 20 if suggestions     — 20
        total = min(100, sum of above)

    Overall score: ``avg(dimension_scores) * 100``, mapped to 1-10,000.

    Returns a validated ``EvaluationResult`` model.
    """
    per_dim_threshold = threshold / 100.0
    dimension_scores: dict[str, dict] = {}
    weak_dims: list[str] = []

    for dim in relevant_dimensions:
        cat = _DIM_TO_CATEGORY.get(dim)
        if cat is None:
            continue

        findings = [f for f in report.findings if f.category == cat]
        count = len(findings)

        if count == 0:
            dimension_scores[dim] = {
                "score": 0.0,
                "finding_count": 0,
                "avg_confidence": 0.0,
                "has_suggestions": False,
            }
            weak_dims.append(dim)
            continue

        avg_conf = sum(f.confidence for f in findings) / count
        has_sugg = any(f.suggestion for f in findings)

        score = min(100.0, (
            min(50.0, count * 15.0)
            + avg_conf * 30.0
            + (20.0 if has_sugg else 0.0)
        ))

        dimension_scores[dim] = {
            "score": round(score, 1),
            "finding_count": count,
            "avg_confidence": round(avg_conf, 3),
            "has_suggestions": has_sugg,
        }

        if score < per_dim_threshold:
            weak_dims.append(dim)

    if not dimension_scores:
        overall = 1.0
    else:
        avg = sum(d["score"] for d in dimension_scores.values()) / len(dimension_scores)
        overall = max(1.0, round(avg * 100.0, 1))

    return validate_with_retry(
        EvaluationResult,
        {
            "dimension_scores": dimension_scores,
            "overall_score": overall,
            "weak_dimensions": weak_dims,
        },
        context="evaluate",
    )


# ---------------------------------------------------------------------------
# Stage 3: Planner → ImplementationPlan
# ---------------------------------------------------------------------------

def plan(evaluation: EvaluationResult, threshold: int = 8500) -> ImplementationPlan:
    """Build a refinement plan targeting weak dimensions.

    Returns a validated ``ImplementationPlan`` model with the chosen
    strategy (``"focused_rerun"`` or ``"converged"``).
    """
    weak = evaluation.weak_dimensions
    if not weak:
        strategy = "converged"
    else:
        strategy = "focused_rerun"

    return validate_with_retry(
        ImplementationPlan,
        {"weak_dimensions": weak, "strategy": strategy},
        context="plan",
    )


# ---------------------------------------------------------------------------
# Stage 4: Focused LLM re-review (the "coder") → GeneratedCode
# ---------------------------------------------------------------------------

def _focused_llm_review(
    source: str,
    file_path: str,
    dimension: str,
    existing_findings: list[Finding],
) -> GeneratedCode:
    """Run a dimension-focused LLM review and return a ``GeneratedCode`` model.

    If the LLM response fails schema validation, the call is retried once.
    """
    focus_prompt = _FOCUSED_PROMPTS.get(dimension)
    if not focus_prompt:
        return GeneratedCode(findings=[], dimension=dimension, file_path=file_path)

    existing_titles = "\n".join(
        f"- {f.title}" for f in existing_findings[:20]
    ) or "None"

    system_content = (
        "You are an expert Python code reviewer.\n\n"
        f"{focus_prompt}\n\n"
        "For each finding, respond with a JSON array of objects with fields:\n"
        '- "title": concise title\n'
        '- "description": detailed explanation\n'
        '- "severity": one of "critical", "high", "medium", "low", "info"\n'
        '- "category": one of "logic_bug", "security", "error_handling", '
        '"concurrency", "performance", "code_quality", "type_safety", '
        '"best_practice"\n'
        '- "start_line": line number\n'
        '- "end_line": line number\n'
        '- "suggestion": how to fix\n'
        '- "confidence": float 0.0-1.0\n\n'
        "Issues already found (do NOT duplicate these):\n"
        f"{existing_titles}\n\n"
        "Respond ONLY with the JSON array, no markdown. "
        "If no new issues found, return: []"
    )

    user_content = f"```python\n{source}\n```"

    try:
        from langchain_core.messages import HumanMessage, SystemMessage
        from langchain_openai import ChatOpenAI
    except ImportError:
        logger.warning("langchain not available — skipping focused LLM review")
        return GeneratedCode(findings=[], dimension=dimension, file_path=file_path)

    model_name = os.environ.get("OPENAI_MODEL", "gpt-4o")
    raw_response: str | None = None

    for attempt in range(2):
        try:
            llm = ChatOpenAI(model=model_name, temperature=0, max_tokens=4096)
            response = llm.invoke([
                SystemMessage(content=system_content),
                HumanMessage(content=user_content),
            ])
            raw_response = response.content
        except Exception as e:
            logger.warning("Focused LLM review for '%s' failed: %s", dimension, e)
            return GeneratedCode(
                findings=[], dimension=dimension,
                file_path=file_path, raw_response=None,
            )

        findings = _parse_llm_findings(raw_response, file_path)
        result = GeneratedCode(
            findings=findings,
            dimension=dimension,
            file_path=file_path,
            raw_response=raw_response,
        )

        if findings or attempt == 1:
            return result

        logger.warning(
            "No findings parsed for dimension '%s' (attempt %d), retrying LLM call",
            dimension, attempt + 1,
        )

    return GeneratedCode(
        findings=[], dimension=dimension,
        file_path=file_path, raw_response=raw_response,
    )


def _parse_llm_findings(raw: str, file_path: str) -> list[Finding]:
    """Parse a JSON array from an LLM response into Finding objects."""
    text = raw.strip()
    if text.startswith("```"):
        lines = text.split("\n")
        lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines)

    try:
        items = json.loads(text)
    except json.JSONDecodeError:
        return []

    if not isinstance(items, list):
        return []

    category_map = {c.value: c for c in FindingCategory}
    severity_map = {s.value: s for s in Severity}
    findings: list[Finding] = []

    for item in items:
        if not isinstance(item, dict):
            continue
        try:
            cat_str = item.get("category", "code_quality")
            sev_str = item.get("severity", "medium")
            findings.append(
                Finding(
                    id=f"refine:{cat_str}:{file_path}:{item.get('start_line', 0)}",
                    title=item.get("title", "Refinement Finding"),
                    description=item.get("description", ""),
                    severity=severity_map.get(sev_str, Severity.MEDIUM),
                    category=category_map.get(cat_str, FindingCategory.CODE_QUALITY),
                    source=FindingSource.LLM_REVIEW,
                    location=Location(
                        file=file_path,
                        start_line=item.get("start_line", 0),
                        end_line=item.get("end_line"),
                    ),
                    suggestion=item.get("suggestion"),
                    confidence=float(item.get("confidence", 0.8)),
                )
            )
        except (KeyError, ValueError, TypeError):
            continue

    return findings


# ---------------------------------------------------------------------------
# Main refinement loop
# ---------------------------------------------------------------------------

def refine_until_threshold(
    spec: str,
    threshold: int = 8500,
    max_iter: int = 3,
    use_llm: bool = True,
) -> dict:
    """Run the autonomous refinement loop.

    Stages per iteration:
        1. **Decompose** — identify relevant review dimensions from source.
        2. **Code** (initial only) — run the full pipeline.
        3. **Evaluate** — score review quality per dimension and overall.
        4. **Plan** — identify weak dimensions below the per-dim threshold.
        5. **Refine** — re-run focused LLM reviews on weak dimensions only.
        6. Repeat 3-5 until converged or ``max_iter`` reached.

    Args:
        spec: File path to the Python file to review.
        threshold: Target score on the 1-10,000 scale (default 8500).
        max_iter: Maximum refinement iterations (default 3).
        use_llm: Whether to use LLM review (requires ``OPENAI_API_KEY``).

    Returns:
        dict with keys: ``report``, ``iterations``, ``final_score``,
        ``converged``, ``total_duration_ms``.
    """
    total_start = time.time()

    path = Path(spec)
    if path.is_file():
        source = path.read_text()
        file_path = str(path.resolve())
    else:
        source = spec
        file_path = "snippet.py"

    # Stage 1: Decompose → RequirementExtraction
    extraction = decompose(source)
    relevant_dims = extraction.relevant_dimensions
    logger.info("Decomposed dimensions: %s", relevant_dims)

    # Stage 2: Initial full-pipeline review
    if use_llm:
        report = review_file(file_path, source=source)
    else:
        report = review_file_no_llm(file_path, source=source)

    iterations: list[dict] = []
    previous_score = 0.0

    for i in range(max_iter):
        iter_start = time.time()

        # Stage 3: Evaluate → EvaluationResult
        evaluation = evaluate(report, relevant_dims, threshold)
        current_score = evaluation.overall_score
        delta = current_score - previous_score if i > 0 else 0.0

        iter_entry = {
            "iteration": i + 1,
            "score_breakdown": {
                d: info.score
                for d, info in evaluation.dimension_scores.items()
            },
            "overall_score": current_score,
            "delta": round(delta, 1),
            "weak_dimensions": evaluation.weak_dimensions,
            "findings_added": 0,
            "duration_ms": 0.0,
        }

        logger.info(
            "Iteration %d: score=%.0f/10000, delta=%+.0f, weak=%s",
            i + 1, current_score, delta, evaluation.weak_dimensions,
        )

        if current_score >= threshold:
            logger.info(
                "Converged at iteration %d: %.0f >= %d",
                i + 1, current_score, threshold,
            )
            iter_entry["duration_ms"] = round(
                (time.time() - iter_start) * 1000, 1
            )
            iterations.append(iter_entry)
            break

        if not use_llm or not evaluation.weak_dimensions:
            logger.info("No further refinement possible")
            iter_entry["duration_ms"] = round(
                (time.time() - iter_start) * 1000, 1
            )
            iterations.append(iter_entry)
            break

        # Stage 4: Plan → ImplementationPlan
        refinement_plan = plan(evaluation, threshold)

        # Stage 5: Focused re-review on weak dimensions → GeneratedCode
        added = 0
        for dim in refinement_plan.weak_dimensions:
            result = _focused_llm_review(
                source, file_path, dim, report.findings,
            )
            if result.findings:
                before = len(report.findings)
                report.findings = _deduplicate(report.findings + result.findings)
                added += len(report.findings) - before
                report.compute_summary()

        iter_entry["findings_added"] = added
        iter_entry["duration_ms"] = round(
            (time.time() - iter_start) * 1000, 1
        )
        iterations.append(iter_entry)
        previous_score = current_score

    # Final evaluation
    final_eval = evaluate(report, relevant_dims, threshold)
    total_duration = round((time.time() - total_start) * 1000, 1)

    result = {
        "report": report,
        "iterations": iterations,
        "final_score": final_eval.overall_score,
        "converged": final_eval.overall_score >= threshold,
        "total_duration_ms": total_duration,
    }

    logger.info(
        "Refinement complete: score=%.0f, converged=%s, iterations=%d, duration=%.0fms",
        result["final_score"], result["converged"],
        len(iterations), total_duration,
    )

    return result
