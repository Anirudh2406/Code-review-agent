"""Agent state schema for the LangGraph code review pipeline."""

from __future__ import annotations

from typing import TypedDict

from ..models.findings import CodeStructure, Finding


class ReviewState(TypedDict, total=False):
    """State passed through the review graph nodes."""

    file_path: str
    source_code: str
    code_structure: CodeStructure | None
    static_findings: list[Finding]
    pattern_findings: list[Finding]
    llm_findings: list[Finding]
    all_findings: list[Finding]
    error: str | None
