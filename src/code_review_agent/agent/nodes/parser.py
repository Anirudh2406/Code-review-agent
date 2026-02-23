"""AST parser node — extracts structural information from Python source."""

from __future__ import annotations

from ...analyzers.ast_analyzer import analyze_file
from ...analyzers.complexity import check_complexity
from ...analyzers.patterns import detect_patterns
from ..state import ReviewState


def parse_node(state: ReviewState) -> ReviewState:
    """Parse the source code and extract structure + pattern findings."""
    file_path = state["file_path"]
    source = state["source_code"]

    try:
        structure = analyze_file(file_path, source)
        pattern_findings = detect_patterns(file_path, source)
        complexity_findings = check_complexity(file_path, source)
        all_pattern = pattern_findings + complexity_findings
    except Exception as e:
        return {
            **state,
            "code_structure": None,
            "pattern_findings": [],
            "error": f"AST parsing failed: {e}",
        }

    return {
        **state,
        "code_structure": structure,
        "pattern_findings": all_pattern,
        "error": None,
    }
