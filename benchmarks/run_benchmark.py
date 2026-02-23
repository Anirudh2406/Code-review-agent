"""Automated benchmark runner for the code review agent.

Runs the agent against all test cases, compares findings to ground truth,
and computes the performance score on a 1-10,000 scale.

Usage:
    python benchmarks/run_benchmark.py [--no-llm] [--output results/agent_results.json]
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from code_review_agent.agent.graph import review_file, review_file_no_llm
from code_review_agent.models.findings import FindingCategory, Severity
from code_review_agent.models.report import BenchmarkResult, BenchmarkSuite


BENCHMARKS_DIR = Path(__file__).resolve().parent
GROUND_TRUTH_PATH = BENCHMARKS_DIR / "ground_truth.json"

SEVERITY_MAP = {s.value: s for s in Severity}
CATEGORY_MAP = {c.value: c for c in FindingCategory}


def load_ground_truth() -> list[dict]:
    with open(GROUND_TRUTH_PATH) as f:
        data = json.load(f)
    return data["test_cases"]


def run_single_test(test_case: dict, use_llm: bool = True) -> BenchmarkResult:
    """Run the agent on a single test case and compare to ground truth."""
    file_path = str(BENCHMARKS_DIR / test_case["file"])
    test_id = test_case["id"]
    expected = test_case["expected_findings"]

    start = time.time()
    try:
        if use_llm:
            report = review_file(file_path)
        else:
            report = review_file_no_llm(file_path)
    except Exception as e:
        print(f"  ERROR: {e}")
        return BenchmarkResult(
            test_case_id=test_id,
            file_path=file_path,
            expected_findings=[e["description"] for e in expected],
        )
    duration = (time.time() - start) * 1000

    detected = []
    missed = []
    severity_matches = 0

    for exp in expected:
        matched = _find_matching_finding(report.findings, exp)
        if matched:
            detected.append(exp["description"])
            if matched.severity.value == exp["severity"]:
                severity_matches += 1
        else:
            missed.append(exp["description"])

    false_positives = []
    for finding in report.findings:
        is_expected = False
        for exp in expected:
            if _matches(finding, exp):
                is_expected = True
                break
        if not is_expected:
            false_positives.append(finding.title)

    return BenchmarkResult(
        test_case_id=test_id,
        file_path=file_path,
        expected_findings=[e["description"] for e in expected],
        detected_findings=detected,
        false_positives=false_positives,
        missed_findings=missed,
        severity_matches=severity_matches,
        severity_total=len(expected),
        review_duration_ms=duration,
    )


def _find_matching_finding(findings, expected):
    """Find a finding that matches the expected description."""
    exp_cat = expected.get("category", "")
    exp_sev = expected.get("severity", "")
    line_range = expected.get("line_range", [0, 0])

    for finding in findings:
        cat_match = finding.category.value == exp_cat or not exp_cat
        line_match = True
        if line_range[0] > 0:
            line_match = abs(finding.location.start_line - line_range[0]) <= 5

        desc_keywords = _extract_keywords(expected["description"])
        title_lower = finding.title.lower()
        desc_lower = finding.description.lower()
        text = title_lower + " " + desc_lower
        keyword_match = sum(1 for kw in desc_keywords if kw in text) >= len(desc_keywords) * 0.3

        if cat_match and line_match and keyword_match:
            return finding
    return None


def _matches(finding, expected):
    """Check if a finding matches an expected finding (looser matching for FP calculation)."""
    exp_cat = expected.get("category", "")
    line_range = expected.get("line_range", [0, 0])

    cat_match = finding.category.value == exp_cat or not exp_cat
    line_match = True
    if line_range[0] > 0:
        line_match = abs(finding.location.start_line - line_range[0]) <= 8

    return cat_match and line_match


def _extract_keywords(description: str) -> list[str]:
    """Extract meaningful keywords from a description."""
    stop_words = {"in", "the", "a", "an", "of", "to", "is", "and", "or", "for", "with", "not", "instead"}
    words = description.lower().split()
    return [w for w in words if w not in stop_words and len(w) > 2]


def run_all(use_llm: bool = True) -> BenchmarkSuite:
    test_cases = load_ground_truth()
    results = []

    print(f"Running {len(test_cases)} test cases {'with' if use_llm else 'without'} LLM...\n")

    for i, tc in enumerate(test_cases, 1):
        print(f"[{i}/{len(test_cases)}] {tc['id']}...", end=" ", flush=True)
        result = run_single_test(tc, use_llm)
        results.append(result)
        detected = len(result.detected_findings)
        total = len(result.expected_findings)
        fps = len(result.false_positives)
        print(f"detected {detected}/{total}, FP={fps}, {result.review_duration_ms:.0f}ms")

    suite = BenchmarkSuite(
        results=results,
        model_used="gpt-4o" if use_llm else "none (static-only)",
    )

    return suite


def print_summary(suite: BenchmarkSuite) -> None:
    print("\n" + "=" * 60)
    print("BENCHMARK RESULTS")
    print("=" * 60)
    print(f"Model:                   {suite.model_used}")
    print(f"Test cases:              {len(suite.results)}")
    print(f"Detection rate:          {suite.overall_detection_rate:.1%}")
    print(f"False positive rate:     {suite.overall_false_positive_rate:.1%}")
    print(f"Severity accuracy:       {suite.overall_severity_accuracy:.1%}")
    print(f"")
    print(f"SCORE: {suite.score:.0f} / 10,000")
    print("=" * 60)

    breakdown = suite.category_breakdown()
    if breakdown:
        print("\nCategory Breakdown:")
        print(f"{'Category':<25} {'Detection':<12} {'FP Rate':<12} {'Cases'}")
        print("-" * 60)
        for cat, stats in sorted(breakdown.items()):
            print(
                f"{cat:<25} {stats['detection_rate']:.1%}"
                f"{'':>5}{stats['false_positive_rate']:.1%}"
                f"{'':>7}{int(stats['count'])}"
            )


def main():
    import argparse

    parser = argparse.ArgumentParser(description="Run code review agent benchmarks")
    parser.add_argument("--no-llm", action="store_true", help="Skip LLM review")
    parser.add_argument(
        "--output", "-o",
        default=str(BENCHMARKS_DIR / "results" / "agent_results.json"),
        help="Output file for results",
    )
    args = parser.parse_args()

    suite = run_all(use_llm=not args.no_llm)

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(suite.model_dump_json(indent=2))
    print(f"\nResults saved to: {output_path}")

    print_summary(suite)


if __name__ == "__main__":
    main()
