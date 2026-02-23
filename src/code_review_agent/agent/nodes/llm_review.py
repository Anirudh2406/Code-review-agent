"""LLM deep review node — uses GPT-4o for semantic code analysis."""

from __future__ import annotations

import json
import os

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI

from ...models.findings import (
    Finding,
    FindingCategory,
    FindingSource,
    Location,
    Severity,
)
from ..state import ReviewState

SYSTEM_PROMPT = """\
You are an expert Python code reviewer. Analyze the provided code for:

1. **Logic bugs**: Off-by-one errors, incorrect conditions, wrong operator usage, \
algorithm mistakes, edge cases not handled
2. **Security vulnerabilities**: Injection risks, unsafe deserialization, path traversal, \
SSRF, information leakage
3. **Error handling gaps**: Missing exception handling, unclosed resources, \
swallowed exceptions
4. **Concurrency issues**: Race conditions, deadlocks, thread-unsafe operations, \
improper async/await usage
5. **Performance problems**: O(n²) where O(n) suffices, memory leaks, \
unnecessary allocations
6. **Type safety**: Potential None dereferences, type confusion, unsafe casts

For each finding, respond with a JSON array of objects with these exact fields:
- "title": concise title
- "description": detailed explanation of the issue
- "severity": one of "critical", "high", "medium", "low", "info"
- "category": one of "logic_bug", "security", "error_handling", "concurrency", \
"performance", "code_quality", "type_safety", "best_practice"
- "start_line": line number where the issue starts
- "end_line": line number where the issue ends (or same as start_line)
- "suggestion": how to fix the issue
- "confidence": float 0.0-1.0

Focus on non-obvious issues that static analysis tools would miss. \
Do NOT report style issues or formatting. \
If the code looks clean, return an empty array: []

Respond ONLY with the JSON array, no markdown formatting or extra text."""

REVIEW_TEMPLATE = """\
## File: {file_path}

## Code Structure Summary:
- Functions: {function_count}
- Classes: {class_count}
- Total lines: {total_lines}
- Has type annotations: {has_annotations}

## Issues already found by static analysis (avoid duplicating these):
{existing_issues}

## Source Code:
```python
{source_code}
```"""


def llm_review_node(state: ReviewState) -> ReviewState:
    """Send code to GPT-4o for deep semantic review."""
    source = state["source_code"]
    file_path = state["file_path"]
    structure = state.get("code_structure")
    static_findings = state.get("static_findings", [])
    pattern_findings = state.get("pattern_findings", [])

    existing_titles = [f.title for f in static_findings + pattern_findings]
    existing_summary = "\n".join(f"- {t}" for t in existing_titles[:20]) or "None"

    user_content = REVIEW_TEMPLATE.format(
        file_path=file_path,
        function_count=len(structure.functions) if structure else 0,
        class_count=len(structure.classes) if structure else 0,
        total_lines=len(source.splitlines()),
        has_annotations=str(structure.has_type_annotations) if structure else "unknown",
        existing_issues=existing_summary,
        source_code=source,
    )

    model_name = os.environ.get("OPENAI_MODEL", "gpt-4o")

    try:
        llm = ChatOpenAI(model=model_name, temperature=0, max_tokens=4096)
        response = llm.invoke([
            SystemMessage(content=SYSTEM_PROMPT),
            HumanMessage(content=user_content),
        ])
        raw = response.content
    except Exception as e:
        return {**state, "llm_findings": [], "error": f"LLM review failed: {e}"}

    findings = _parse_llm_response(raw, file_path)
    return {**state, "llm_findings": findings}


def _parse_llm_response(raw: str, file_path: str) -> list[Finding]:
    """Parse the LLM JSON response into Finding objects."""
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

    findings = []
    category_map = {c.value: c for c in FindingCategory}
    severity_map = {s.value: s for s in Severity}

    for item in items:
        if not isinstance(item, dict):
            continue
        try:
            cat_str = item.get("category", "code_quality")
            sev_str = item.get("severity", "medium")

            findings.append(
                Finding(
                    id=f"llm:{cat_str}:{file_path}:{item.get('start_line', 0)}",
                    title=item.get("title", "LLM Finding"),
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
