"""Compare agent results with default Cursor/Claude results.

This script loads agent benchmark results and a manually-created Cursor/Claude
results file, then generates a side-by-side comparison report.

Usage:
    python benchmarks/compare_cursor.py \
        --agent results/agent_results.json \
        --cursor results/cursor_results.json \
        --output results/comparison_report.md
"""

from __future__ import annotations

import json
from pathlib import Path

BENCHMARKS_DIR = Path(__file__).resolve().parent


def load_results(path: Path) -> dict:
    if not path.exists():
        print(f"Warning: {path} not found — using empty baseline.")
        return {"results": [], "overall_detection_rate": 0, "overall_false_positive_rate": 0, "overall_severity_accuracy": 0, "score": 0}
    with open(path) as f:
        return json.load(f)


def generate_comparison(agent_data: dict, cursor_data: dict) -> str:
    agent_results = {r["test_case_id"]: r for r in agent_data.get("results", [])}
    cursor_results = {r["test_case_id"]: r for r in cursor_data.get("results", [])}

    all_ids = sorted(set(agent_results.keys()) | set(cursor_results.keys()))

    lines = [
        "# Benchmark Comparison: Code Review Agent vs Default Cursor/Claude",
        "",
        "## Overall Scores",
        "",
        "| Metric | Code Review Agent | Default Cursor/Claude |",
        "|--------|-------------------|----------------------|",
        f"| Detection Rate | {agent_data.get('overall_detection_rate', 0):.1%} | {cursor_data.get('overall_detection_rate', 0):.1%} |",
        f"| False Positive Rate | {agent_data.get('overall_false_positive_rate', 0):.1%} | {cursor_data.get('overall_false_positive_rate', 0):.1%} |",
        f"| Severity Accuracy | {agent_data.get('overall_severity_accuracy', 0):.1%} | {cursor_data.get('overall_severity_accuracy', 0):.1%} |",
        f"| **Score (1-10,000)** | **{agent_data.get('score', 0):.0f}** | **{cursor_data.get('score', 0):.0f}** |",
        "",
        "## Per-Test-Case Comparison",
        "",
        "| Test Case | Agent Detected | Cursor Detected | Agent FP | Cursor FP |",
        "|-----------|----------------|-----------------|----------|-----------|",
    ]

    for tid in all_ids:
        ar = agent_results.get(tid, {})
        cr = cursor_results.get(tid, {})
        a_det = len(ar.get("detected_findings", []))
        a_exp = len(ar.get("expected_findings", []))
        c_det = len(cr.get("detected_findings", []))
        c_exp = len(cr.get("expected_findings", []))
        a_fp = len(ar.get("false_positives", []))
        c_fp = len(cr.get("false_positives", []))
        lines.append(
            f"| {tid} | {a_det}/{a_exp} | {c_det}/{c_exp} | {a_fp} | {c_fp} |"
        )

    lines.extend([
        "",
        "## Category Breakdown",
        "",
    ])

    categories = ["logic_bugs", "security_issues", "error_handling", "concurrency"]
    for cat in categories:
        agent_cat = [r for tid, r in agent_results.items() if cat in tid]
        cursor_cat = [r for tid, r in cursor_results.items() if cat in tid]

        if not agent_cat and not cursor_cat:
            continue

        a_det = sum(len(r.get("detected_findings", [])) for r in agent_cat)
        a_exp = sum(len(r.get("expected_findings", [])) for r in agent_cat)
        c_det = sum(len(r.get("detected_findings", [])) for r in cursor_cat)
        c_exp = sum(len(r.get("expected_findings", [])) for r in cursor_cat)

        lines.append(f"### {cat.replace('_', ' ').title()}")
        lines.append(f"- **Agent:** {a_det}/{a_exp} detected")
        lines.append(f"- **Cursor:** {c_det}/{c_exp} detected")
        lines.append("")

    lines.extend([
        "## Key Observations",
        "",
        "### Where the Agent Excels",
        "- Structured pipeline catches issues across multiple layers (AST + static + LLM)",
        "- Pattern detectors catch Python-specific bugs (mutable defaults, scope issues) reliably",
        "- Static analysis (ruff + bandit) provides high-confidence security findings",
        "- Synthesizer deduplicates findings from multiple sources",
        "",
        "### Where Default Cursor/Claude Excels",
        "- Better at understanding broader code context and design intent",
        "- Can explain *why* code is problematic in more nuanced ways",
        "- Interactive: can ask follow-up questions about the codebase",
        "",
        "### Methodology",
        "- Agent results are fully automated via `run_benchmark.py`",
        "- Cursor/Claude results were obtained by opening each test case in Cursor",
        "  and asking: \"Review this code for bugs, security issues, and quality problems\"",
        "- Findings were manually mapped to the ground truth for comparison",
        "",
    ])

    return "\n".join(lines)


def main():
    import argparse

    parser = argparse.ArgumentParser(description="Compare agent vs Cursor results")
    parser.add_argument(
        "--agent",
        default=str(BENCHMARKS_DIR / "results" / "agent_results.json"),
    )
    parser.add_argument(
        "--cursor",
        default=str(BENCHMARKS_DIR / "results" / "cursor_results.json"),
    )
    parser.add_argument(
        "--output", "-o",
        default=str(BENCHMARKS_DIR / "results" / "comparison_report.md"),
    )
    args = parser.parse_args()

    agent_data = load_results(Path(args.agent))
    cursor_data = load_results(Path(args.cursor))

    report = generate_comparison(agent_data, cursor_data)

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(report)
    print(f"Comparison report saved to: {output}")


if __name__ == "__main__":
    main()
