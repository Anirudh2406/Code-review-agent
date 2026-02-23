"""Deterministic benchmark runner: side-by-side agent vs baseline comparison.

Runs a curated set of benchmark cases through both the specialized agent pipeline
and a simulated baseline (generic LLM prompt or stored Cursor/Claude results),
scores both against the same ground truth, and outputs a structured comparison.

Scoring dimensions:
    Coverage     — fraction of expected findings detected
    Correctness  — precision: true positives / all reported findings
    Structure    — quality of finding metadata (description, suggestion, line)
    Security     — detection rate on security-category findings
    Edge Cases   — detection rate on logic/concurrency findings
    Final Score  — weighted composite on a 1–10,000 scale

Usage:
    python benchmarks/run_benchmarks.py [--no-llm] [--output benchmarks/results.json]
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from code_review_agent.agent.graph import review_file, review_file_no_llm
from code_review_agent.models.findings import (
    Finding,
    FindingCategory,
    FindingSource,
    Location,
    Severity,
)

BENCHMARKS_DIR = Path(__file__).resolve().parent
GROUND_TRUTH_PATH = BENCHMARKS_DIR / "ground_truth.json"
OUTPUTS_DIR = BENCHMARKS_DIR / "outputs"
CURSOR_RESULTS_PATH = BENCHMARKS_DIR / "results" / "cursor_results.json"

BENCHMARK_CASES = [
    {
        "name": "sql_command_injection",
        "prompt": "Review for SQL injection, command injection, and code execution vulnerabilities.",
        "file": "test_cases/security_issues/injection.py",
        "ground_truth_id": "security_issues/injection",
    },
    {
        "name": "hardcoded_credentials",
        "prompt": "Review for hardcoded secrets, API keys, and credential management issues.",
        "file": "test_cases/security_issues/hardcoded_secrets.py",
        "ground_truth_id": "security_issues/hardcoded_secrets",
    },
    {
        "name": "unsafe_deserialization",
        "prompt": "Review for unsafe deserialization and arbitrary code execution risks.",
        "file": "test_cases/security_issues/unsafe_deserialization.py",
        "ground_truth_id": "security_issues/unsafe_deserialization",
    },
    {
        "name": "off_by_one_logic",
        "prompt": "Review for off-by-one errors, incorrect ranges, and indexing bugs.",
        "file": "test_cases/logic_bugs/off_by_one.py",
        "ground_truth_id": "logic_bugs/off_by_one",
    },
    {
        "name": "mutable_default_bugs",
        "prompt": "Review for mutable default arguments and shared state mutation bugs.",
        "file": "test_cases/logic_bugs/mutation_bugs.py",
        "ground_truth_id": "logic_bugs/mutation_bugs",
    },
    {
        "name": "swallowed_exceptions",
        "prompt": "Review for swallowed exceptions, bare excepts, and error handling anti-patterns.",
        "file": "test_cases/error_handling/swallowed_exceptions.py",
        "ground_truth_id": "error_handling/swallowed_exceptions",
    },
    {
        "name": "return_in_finally",
        "prompt": "Review for return-in-finally bugs and exception suppression issues.",
        "file": "test_cases/error_handling/return_in_finally.py",
        "ground_truth_id": "error_handling/return_in_finally",
    },
    {
        "name": "resource_leak_detection",
        "prompt": "Review for resource leaks, unclosed file handles, and missing cleanup.",
        "file": "test_cases/error_handling/resource_leaks.py",
        "ground_truth_id": "error_handling/resource_leaks",
    },
    {
        "name": "race_conditions",
        "prompt": "Review for race conditions, non-atomic operations, and thread safety issues.",
        "file": "test_cases/concurrency/race_conditions.py",
        "ground_truth_id": "concurrency/race_conditions",
    },
    {
        "name": "deadlock_detection",
        "prompt": "Review for deadlock risks, lock ordering issues, and synchronization bugs.",
        "file": "test_cases/concurrency/deadlocks.py",
        "ground_truth_id": "concurrency/deadlocks",
    },
]

_SECURITY_CATEGORIES = frozenset({"security"})
_EDGE_CASE_CATEGORIES = frozenset({"logic_bug", "concurrency", "performance"})

_DIM_WEIGHTS = {
    "coverage": 0.25,
    "correctness": 0.20,
    "structure": 0.15,
    "security": 0.20,
    "edge_cases": 0.20,
}

_STOP_WORDS = frozenset({
    "in", "the", "a", "an", "of", "to", "is", "and", "or", "for", "with", "not", "instead",
})


# ---------------------------------------------------------------------------
# Data loading
# ---------------------------------------------------------------------------


def load_ground_truth() -> dict[str, dict]:
    """Load and index ground truth by test case id."""
    with open(GROUND_TRUTH_PATH) as f:
        data = json.load(f)
    return {tc["id"]: tc for tc in data["test_cases"]}


def load_cursor_baseline() -> dict[str, dict]:
    """Load stored Cursor/Claude baseline results, indexed by test_case_id."""
    if not CURSOR_RESULTS_PATH.exists():
        print(f"  Warning: {CURSOR_RESULTS_PATH} not found; baseline will be empty.\n")
        return {}
    with open(CURSOR_RESULTS_PATH) as f:
        data = json.load(f)
    return {r["test_case_id"]: r for r in data.get("results", [])}


# ---------------------------------------------------------------------------
# Agent runner
# ---------------------------------------------------------------------------


def run_agent_review(
    file_path: str, use_llm: bool,
) -> tuple[list[Finding], float]:
    """Run the full agent pipeline and return (findings, duration_ms)."""
    start = time.time()
    try:
        report = review_file(file_path) if use_llm else review_file_no_llm(file_path)
    except Exception as exc:
        print(f"  [agent error: {exc}]", end="")
        return [], (time.time() - start) * 1000
    return report.findings, (time.time() - start) * 1000


# ---------------------------------------------------------------------------
# Baseline runner (generic LLM or stored results)
# ---------------------------------------------------------------------------

_BASELINE_SYSTEM = (
    "You are a code reviewer. For each issue found, return ONLY a JSON array. "
    "Each element must have: title (str), description (str), "
    "severity (critical|high|medium|low|info), "
    "category (security|logic_bug|error_handling|concurrency|performance|code_quality), "
    "start_line (int), suggestion (str or null)."
)


def run_baseline_llm(
    file_path: str, source: str, prompt: str,
) -> tuple[list[Finding], float]:
    """Run a generic LLM review (simulating default Cursor/Claude behaviour)."""
    try:
        from langchain_core.messages import HumanMessage, SystemMessage
        from langchain_openai import ChatOpenAI
    except ImportError:
        print("  [baseline LLM unavailable — missing langchain_openai]", end="")
        return [], 0.0

    model = os.environ.get("OPENAI_MODEL", "gpt-4o")
    llm = ChatOpenAI(
        model=model,
        temperature=0,
        max_tokens=4096,
        model_kwargs={"seed": 42},
    )

    start = time.time()
    try:
        response = llm.invoke([
            SystemMessage(content=_BASELINE_SYSTEM),
            HumanMessage(content=f"{prompt}\n\n```python\n{source}\n```"),
        ])
        findings = _parse_baseline_json(response.content, file_path)
    except Exception as exc:
        print(f"  [baseline error: {exc}]", end="")
        findings = []
    return findings, (time.time() - start) * 1000


def _parse_baseline_json(text: str, file_path: str) -> list[Finding]:
    """Parse a JSON array of findings from the baseline LLM response."""
    match = re.search(r"\[.*]", text, re.DOTALL)
    if not match:
        return []
    try:
        items = json.loads(match.group(0))
    except json.JSONDecodeError:
        return []

    sev_map = {s.value: s for s in Severity}
    cat_map = {c.value: c for c in FindingCategory}
    findings: list[Finding] = []

    for i, item in enumerate(items):
        sev = sev_map.get(str(item.get("severity", "")).lower(), Severity.MEDIUM)
        cat = cat_map.get(str(item.get("category", "")).lower(), FindingCategory.CODE_QUALITY)
        start_line = int(item.get("start_line", 0) or 0)
        findings.append(Finding(
            id=f"baseline:{i}:{start_line}",
            title=str(item.get("title", "Untitled")),
            description=str(item.get("description", "")),
            severity=sev,
            category=cat,
            source=FindingSource.LLM_REVIEW,
            location=Location(file=file_path, start_line=start_line),
            suggestion=item.get("suggestion"),
            confidence=0.7,
        ))
    return findings


def run_baseline_stored(
    case_id: str, cursor_data: dict[str, dict],
) -> tuple[list[str], list[str], int, int, float]:
    """Return (detected, false_positives, sev_matches, sev_total, ms) from stored data."""
    entry = cursor_data.get(case_id, {})
    return (
        entry.get("detected_findings", []),
        entry.get("false_positives", []),
        entry.get("severity_matches", 0),
        entry.get("severity_total", 0),
        entry.get("review_duration_ms", 0.0),
    )


# ---------------------------------------------------------------------------
# Finding ↔ ground truth matching
# ---------------------------------------------------------------------------


def _extract_keywords(desc: str) -> list[str]:
    return [w for w in desc.lower().split() if w not in _STOP_WORDS and len(w) > 2]


def _finding_matches_expected(finding: Finding, exp: dict) -> bool:
    exp_cat = exp.get("category", "")
    line_range = exp.get("line_range", [0, 0])

    cat_ok = finding.category.value == exp_cat or not exp_cat
    line_ok = True
    if line_range[0] > 0:
        line_ok = abs(finding.location.start_line - line_range[0]) <= 5

    kws = _extract_keywords(exp["description"])
    text = (finding.title + " " + finding.description).lower()
    kw_ok = sum(1 for kw in kws if kw in text) >= max(1, len(kws) * 0.3)

    return cat_ok and line_ok and kw_ok


def match_findings(
    findings: list[Finding], expected: list[dict],
) -> tuple[list[str], list[str], list[str], int]:
    """Match findings against ground truth.

    Returns (detected_descriptions, missed_descriptions, fp_titles, severity_matches).
    """
    detected: list[str] = []
    missed: list[str] = []
    severity_matches = 0
    used: set[int] = set()

    for exp in expected:
        found = False
        for idx, f in enumerate(findings):
            if idx in used:
                continue
            if _finding_matches_expected(f, exp):
                detected.append(exp["description"])
                if f.severity.value == exp["severity"]:
                    severity_matches += 1
                used.add(idx)
                found = True
                break
        if not found:
            missed.append(exp["description"])

    fp_titles = [f.title for idx, f in enumerate(findings) if idx not in used]
    return detected, missed, fp_titles, severity_matches


# ---------------------------------------------------------------------------
# Scoring engine — five dimensions + composite
# ---------------------------------------------------------------------------


def _weighted_composite(scores: dict[str, float | None]) -> float:
    """Compute a weighted final score (1–10,000) with automatic weight redistribution."""
    active: dict[str, float] = {}
    vals: dict[str, float] = {}
    for dim, weight in _DIM_WEIGHTS.items():
        val = scores.get(dim)
        if val is not None:
            active[dim] = weight
            vals[dim] = val
    if not active:
        return 1.0
    w_sum = sum(active.values())
    pct = sum(vals[k] * (active[k] / w_sum) for k in active)
    return max(1.0, pct / 100 * 10_000)


def score_dimensions(
    detected: list[str],
    false_positives: list[str],
    expected: list[dict],
    *,
    findings: list[Finding] | None = None,
    severity_matches: int = 0,
) -> dict:
    """Compute per-dimension scores (0–100) and composite (1–10,000)."""
    n_expected = len(expected)
    n_detected = len(detected)
    n_fp = len(false_positives)

    coverage = (n_detected / n_expected * 100) if n_expected else 100.0

    total_flagged = n_detected + n_fp
    correctness = (n_detected / total_flagged * 100) if total_flagged else 100.0

    if findings:
        qp = 0
        for f in findings:
            if f.description and len(f.description) > 10:
                qp += 1
            if f.suggestion:
                qp += 1
            if f.location.start_line > 0:
                qp += 1
        structure = (qp / (len(findings) * 3) * 100) if findings else 0.0
    else:
        structure = (severity_matches / n_expected * 100) if n_expected else 0.0

    sec_exp = [e for e in expected if e.get("category") in _SECURITY_CATEGORIES]
    security: float | None = None
    if sec_exp:
        security = sum(1 for e in sec_exp if e["description"] in detected) / len(sec_exp) * 100

    edge_exp = [e for e in expected if e.get("category") in _EDGE_CASE_CATEGORIES]
    edge_cases: float | None = None
    if edge_exp:
        edge_cases = sum(1 for e in edge_exp if e["description"] in detected) / len(edge_exp) * 100

    dim_scores = {
        "coverage": coverage,
        "correctness": correctness,
        "structure": structure,
        "security": security,
        "edge_cases": edge_cases,
    }
    final = _weighted_composite(dim_scores)

    return {
        "coverage": round(coverage, 1),
        "correctness": round(correctness, 1),
        "structure": round(structure, 1),
        "security": round(security, 1) if security is not None else None,
        "edge_cases": round(edge_cases, 1) if edge_cases is not None else None,
        "final_score": round(final, 0),
        "findings_count": total_flagged,
        "true_positives": n_detected,
        "false_positives": n_fp,
    }


# ---------------------------------------------------------------------------
# Aggregation across all cases
# ---------------------------------------------------------------------------


def aggregate_scores(case_results: list[dict], role: str) -> dict:
    """Weighted aggregate across all benchmark cases for a given role."""
    tot_exp = tot_det = tot_fp = 0
    tot_quality = tot_qf = 0.0
    tot_sec_exp = tot_sec_det = 0
    tot_edge_exp = tot_edge_det = 0

    for r in case_results:
        s = r[role]
        expected = r["expected"]
        detected_descs = r[f"{role}_detected"]

        tot_exp += len(expected)
        tot_det += s["true_positives"]
        tot_fp += s["false_positives"]

        if s["findings_count"] > 0:
            tot_quality += s["structure"] * s["findings_count"]
            tot_qf += s["findings_count"]

        for e in expected:
            cat = e.get("category", "")
            if cat in _SECURITY_CATEGORIES:
                tot_sec_exp += 1
                if e["description"] in detected_descs:
                    tot_sec_det += 1
            if cat in _EDGE_CASE_CATEGORIES:
                tot_edge_exp += 1
                if e["description"] in detected_descs:
                    tot_edge_det += 1

    coverage = (tot_det / tot_exp * 100) if tot_exp else 0.0
    flagged = tot_det + tot_fp
    correctness = (tot_det / flagged * 100) if flagged else 100.0
    structure = (tot_quality / tot_qf) if tot_qf else 0.0
    security: float | None = (tot_sec_det / tot_sec_exp * 100) if tot_sec_exp else None
    edge_cases: float | None = (tot_edge_det / tot_edge_exp * 100) if tot_edge_exp else None

    dim_scores = {
        "coverage": coverage,
        "correctness": correctness,
        "structure": structure,
        "security": security,
        "edge_cases": edge_cases,
    }
    final = _weighted_composite(dim_scores)

    return {
        "coverage": round(coverage, 1),
        "correctness": round(correctness, 1),
        "structure": round(structure, 1),
        "security": round(security, 1) if security is not None else None,
        "edge_cases": round(edge_cases, 1) if edge_cases is not None else None,
        "final_score": round(final, 0),
    }


# ---------------------------------------------------------------------------
# Raw output storage
# ---------------------------------------------------------------------------


def _save_raw_output(
    case_name: str,
    label: str,
    findings: list[Finding] | None,
    descriptions: list[str] | None,
) -> None:
    OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
    path = OUTPUTS_DIR / f"{case_name}_{label}.md"
    lines = [f"# {label.title()} Review: {case_name}\n"]

    if findings:
        for i, f in enumerate(findings, 1):
            lines.append(f"## {i}. [{f.severity.value.upper()}] {f.title}")
            lines.append(f"**Category:** {f.category.value} | **Line:** {f.location.start_line}")
            lines.append(f"\n{f.description}\n")
            if f.suggestion:
                lines.append(f"**Suggestion:** {f.suggestion}\n")
    elif descriptions:
        for i, d in enumerate(descriptions, 1):
            lines.append(f"{i}. {d}")
    else:
        lines.append("No findings.")

    path.write_text("\n".join(lines))


# ---------------------------------------------------------------------------
# Display
# ---------------------------------------------------------------------------


def _fmt(val: float | None, suffix: str = "%") -> str:
    if val is None:
        return "     —"
    return f"{val:>5.1f}{suffix}"


def print_comparison_table(results: list[dict]) -> None:
    hdr = f"{'Case':<28} {'Covg':>7} {'Corr':>7} {'Stru':>7} {'Secu':>7} {'Edge':>7} {'Score':>7}"
    sep = "-" * len(hdr)

    print(f"\n{'=' * len(hdr)}")
    print("BENCHMARK COMPARISON — Agent vs Baseline")
    print(f"{'=' * len(hdr)}")
    print(hdr)
    print(sep)

    for r in results:
        for role, tag in [("agent", "A"), ("baseline", "B")]:
            s = r[role]
            label = f"{tag}: {r['name']}"
            print(
                f"{label:<28} {_fmt(s['coverage'])} {_fmt(s['correctness'])} "
                f"{_fmt(s['structure'])} {_fmt(s['security'])} "
                f"{_fmt(s['edge_cases'])} {s['final_score']:>6.0f}"
            )
        print(sep)


def print_overall(agent_o: dict, baseline_o: dict) -> None:
    print(f"\n{'OVERALL':>28} {'Covg':>7} {'Corr':>7} {'Stru':>7} {'Secu':>7} {'Edge':>7} {'Score':>7}")
    print("-" * 76)
    for label, o in [("AGENT", agent_o), ("BASELINE", baseline_o)]:
        print(
            f"{label:>28} {_fmt(o['coverage'])} {_fmt(o['correctness'])} "
            f"{_fmt(o['structure'])} {_fmt(o['security'])} "
            f"{_fmt(o['edge_cases'])} {o['final_score']:>6.0f}"
        )


# ---------------------------------------------------------------------------
# Main benchmark loop
# ---------------------------------------------------------------------------


def run_benchmarks(use_llm: bool = True) -> dict:
    gt = load_ground_truth()
    cursor_data = load_cursor_baseline()
    case_results: list[dict] = []
    mode = "with_llm" if use_llm else "static_only"

    print(f"Running {len(BENCHMARK_CASES)} benchmark cases ({mode})...\n")

    for i, case in enumerate(BENCHMARK_CASES, 1):
        name = case["name"]
        gt_id = case["ground_truth_id"]
        file_path = str(BENCHMARKS_DIR / case["file"])
        expected = gt[gt_id]["expected_findings"]
        source = Path(file_path).read_text()

        print(f"[{i:>2}/{len(BENCHMARK_CASES)}] {name:<28}", end=" ", flush=True)

        # Agent
        agent_findings, agent_ms = run_agent_review(file_path, use_llm)
        a_det, _, a_fp, a_sev = match_findings(agent_findings, expected)
        agent_scores = score_dimensions(
            a_det, a_fp, expected, findings=agent_findings, severity_matches=a_sev,
        )
        _save_raw_output(name, "agent", agent_findings, None)

        # Baseline
        if use_llm:
            base_findings, base_ms = run_baseline_llm(file_path, source, case["prompt"])
            b_det, _, b_fp, b_sev = match_findings(base_findings, expected)
            base_scores = score_dimensions(
                b_det, b_fp, expected, findings=base_findings, severity_matches=b_sev,
            )
            _save_raw_output(name, "baseline", base_findings, None)
        else:
            stored = run_baseline_stored(gt_id, cursor_data)
            b_det, b_fp_list = stored[0], stored[1]
            b_sev, _, base_ms = stored[2], stored[3], stored[4]
            base_scores = score_dimensions(
                b_det, b_fp_list, expected, findings=None, severity_matches=b_sev,
            )
            _save_raw_output(name, "baseline", None, b_det)

        entry = {
            "name": name,
            "ground_truth_id": gt_id,
            "expected": expected,
            "agent": agent_scores,
            "agent_detected": a_det,
            "agent_duration_ms": round(agent_ms),
            "baseline": base_scores,
            "baseline_detected": b_det,
            "baseline_duration_ms": round(base_ms),
        }
        case_results.append(entry)

        print(f"agent={agent_scores['final_score']:>5.0f}  baseline={base_scores['final_score']:>5.0f}")

    agent_overall = aggregate_scores(case_results, "agent")
    baseline_overall = aggregate_scores(case_results, "baseline")

    print_comparison_table(case_results)
    print_overall(agent_overall, baseline_overall)

    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "mode": mode,
        "benchmark_cases_count": len(BENCHMARK_CASES),
        "scoring_weights": _DIM_WEIGHTS,
        "cases": [
            {
                "name": r["name"],
                "ground_truth_id": r["ground_truth_id"],
                "agent": r["agent"],
                "agent_duration_ms": r["agent_duration_ms"],
                "baseline": r["baseline"],
                "baseline_duration_ms": r["baseline_duration_ms"],
            }
            for r in case_results
        ],
        "overall": {
            "agent": agent_overall,
            "baseline": baseline_overall,
        },
    }


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(
        description="Deterministic benchmark runner: agent vs baseline comparison",
    )
    parser.add_argument(
        "--no-llm", action="store_true",
        help="Run static-only mode; baseline uses stored Cursor/Claude results",
    )
    parser.add_argument(
        "--output", "-o",
        default=str(BENCHMARKS_DIR / "results.json"),
        help="Output file for structured results (default: benchmarks/results.json)",
    )
    args = parser.parse_args()

    results = run_benchmarks(use_llm=not args.no_llm)

    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(results, indent=2))
    print(f"\nResults saved to: {out}")


if __name__ == "__main__":
    main()
