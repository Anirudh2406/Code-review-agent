"""Synthesizer node — deduplicates findings and builds the final report."""

from __future__ import annotations

import time

from ...models.findings import Finding
from ...models.report import ReviewReport
from ..state import ReviewState


def synthesizer_node(state: ReviewState) -> ReviewState:
    """Combine and deduplicate findings from all sources into a final report."""
    static = state.get("static_findings", [])
    patterns = state.get("pattern_findings", [])
    llm = state.get("llm_findings", [])

    all_raw = static + patterns + llm
    deduped = _deduplicate(all_raw)
    deduped.sort(key=lambda f: (_severity_rank(f), f.location.start_line))

    return {**state, "all_findings": deduped}


def build_report(state: ReviewState, start_time: float, model_name: str) -> ReviewReport:
    """Build a ReviewReport from the final state."""
    findings = state.get("all_findings", [])
    duration = (time.time() - start_time) * 1000

    report = ReviewReport(
        file_path=state["file_path"],
        code_structure=state.get("code_structure"),
        findings=findings,
        review_duration_ms=duration,
        model_used=model_name,
    )
    report.compute_summary()
    return report


def _deduplicate(findings: list[Finding]) -> list[Finding]:
    """Remove duplicate findings based on location and category overlap."""
    seen: dict[str, Finding] = {}
    for f in findings:
        key = f.dedup_key
        if key in seen:
            existing = seen[key]
            if _severity_rank(f) < _severity_rank(existing):
                seen[key] = f
        else:
            seen[key] = f
    return list(seen.values())


def _severity_rank(finding: Finding) -> int:
    from ...models.findings import Severity

    order = {
        Severity.CRITICAL: 0,
        Severity.HIGH: 1,
        Severity.MEDIUM: 2,
        Severity.LOW: 3,
        Severity.INFO: 4,
    }
    return order.get(finding.severity, 99)
