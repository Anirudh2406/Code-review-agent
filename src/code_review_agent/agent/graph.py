"""LangGraph graph definition for the code review pipeline."""

from __future__ import annotations

import os
import time
from pathlib import Path

from langgraph.graph import END, START, StateGraph

from ..models.report import ReviewReport
from .nodes.llm_review import llm_review_node
from .nodes.parser import parse_node
from .nodes.static import static_analysis_node
from .nodes.synthesizer import build_report, synthesizer_node
from .state import ReviewState


def build_review_graph() -> StateGraph:
    """Construct the code review pipeline graph."""
    graph = StateGraph(ReviewState)

    graph.add_node("parser", parse_node)
    graph.add_node("static_analysis", static_analysis_node)
    graph.add_node("llm_review", llm_review_node)
    graph.add_node("synthesizer", synthesizer_node)

    graph.add_edge(START, "parser")
    graph.add_edge("parser", "static_analysis")
    graph.add_edge("static_analysis", "llm_review")
    graph.add_edge("llm_review", "synthesizer")
    graph.add_edge("synthesizer", END)

    return graph


_compiled_graph = None


def get_compiled_graph():
    global _compiled_graph
    if _compiled_graph is None:
        _compiled_graph = build_review_graph().compile()
    return _compiled_graph


def review_file(file_path: str, source: str | None = None) -> ReviewReport:
    """Review a single Python file and return a structured report."""
    path = Path(file_path)
    if source is None:
        source = path.read_text()

    start_time = time.time()
    model_name = os.environ.get("OPENAI_MODEL", "gpt-4o")

    initial_state: ReviewState = {
        "file_path": str(path),
        "source_code": source,
        "code_structure": None,
        "static_findings": [],
        "pattern_findings": [],
        "llm_findings": [],
        "all_findings": [],
        "error": None,
    }

    graph = get_compiled_graph()
    final_state = graph.invoke(initial_state)

    return build_report(final_state, start_time, model_name)


def review_file_no_llm(file_path: str, source: str | None = None) -> ReviewReport:
    """Review using only static analysis (no LLM call). Useful for offline/fast mode."""
    path = Path(file_path)
    if source is None:
        source = path.read_text()

    start_time = time.time()

    initial_state: ReviewState = {
        "file_path": str(path),
        "source_code": source,
        "code_structure": None,
        "static_findings": [],
        "pattern_findings": [],
        "llm_findings": [],
        "all_findings": [],
        "error": None,
    }

    state = parse_node(initial_state)
    state = static_analysis_node(state)
    state = synthesizer_node(state)

    return build_report(state, start_time, "none (static-only)")
