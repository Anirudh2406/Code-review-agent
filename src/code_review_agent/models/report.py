"""Review report generation and models."""

from __future__ import annotations

from datetime import datetime, timezone

from pydantic import BaseModel, Field, computed_field

from .findings import CodeStructure, Finding, FindingCategory, Severity


class ReviewSummary(BaseModel):
    """Aggregated summary statistics for a review."""

    total_findings: int = 0
    by_severity: dict[str, int] = Field(default_factory=dict)
    by_category: dict[str, int] = Field(default_factory=dict)
    by_source: dict[str, int] = Field(default_factory=dict)

    @computed_field
    @property
    def risk_score(self) -> float:
        """Weighted risk score: critical=10, high=5, medium=2, low=0.5, info=0."""
        weights = {
            Severity.CRITICAL.value: 10.0,
            Severity.HIGH.value: 5.0,
            Severity.MEDIUM.value: 2.0,
            Severity.LOW.value: 0.5,
            Severity.INFO.value: 0.0,
        }
        return sum(
            count * weights.get(sev, 0) for sev, count in self.by_severity.items()
        )


class ReviewReport(BaseModel):
    """Complete code review report for a file or set of files."""

    file_path: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    code_structure: CodeStructure | None = None
    findings: list[Finding] = Field(default_factory=list)
    summary: ReviewSummary = Field(default_factory=ReviewSummary)
    review_duration_ms: float | None = None
    model_used: str | None = None

    def compute_summary(self) -> ReviewSummary:
        by_severity: dict[str, int] = {}
        by_category: dict[str, int] = {}
        by_source: dict[str, int] = {}
        for f in self.findings:
            by_severity[f.severity.value] = by_severity.get(f.severity.value, 0) + 1
            by_category[f.category.value] = by_category.get(f.category.value, 0) + 1
            by_source[f.source.value] = by_source.get(f.source.value, 0) + 1
        self.summary = ReviewSummary(
            total_findings=len(self.findings),
            by_severity=by_severity,
            by_category=by_category,
            by_source=by_source,
        )
        return self.summary

    def to_markdown(self) -> str:
        self.compute_summary()
        lines = [
            f"# Code Review Report: `{self.file_path}`",
            "",
            f"**Date:** {self.timestamp.strftime('%Y-%m-%d %H:%M:%S UTC')}",
            f"**Findings:** {self.summary.total_findings}",
            f"**Risk Score:** {self.summary.risk_score:.1f}",
            "",
        ]
        if self.model_used:
            lines.append(f"**Model:** {self.model_used}")
            lines.append("")
        if self.review_duration_ms is not None:
            lines.append(f"**Review Time:** {self.review_duration_ms:.0f}ms")
            lines.append("")

        lines.append("## Summary")
        lines.append("")
        if self.summary.by_severity:
            lines.append("| Severity | Count |")
            lines.append("|----------|-------|")
            for sev in ["critical", "high", "medium", "low", "info"]:
                count = self.summary.by_severity.get(sev, 0)
                if count:
                    lines.append(f"| {sev.upper()} | {count} |")
            lines.append("")

        if not self.findings:
            lines.append("No issues found. Code looks clean!")
            return "\n".join(lines)

        severity_order = {
            Severity.CRITICAL: 0,
            Severity.HIGH: 1,
            Severity.MEDIUM: 2,
            Severity.LOW: 3,
            Severity.INFO: 4,
        }
        sorted_findings = sorted(
            self.findings, key=lambda f: severity_order.get(f.severity, 99)
        )

        lines.append("## Findings")
        lines.append("")
        for i, finding in enumerate(sorted_findings, 1):
            sev_badge = _severity_badge(finding.severity)
            lines.append(f"### {i}. {sev_badge} {finding.title}")
            lines.append("")
            lines.append(
                f"**Category:** {finding.category.value} | "
                f"**Source:** {finding.source.value} | "
                f"**Line:** {finding.location.start_line}"
            )
            lines.append("")
            lines.append(finding.description)
            lines.append("")
            if finding.code_snippet:
                lines.append("```python")
                lines.append(finding.code_snippet)
                lines.append("```")
                lines.append("")
            if finding.suggestion:
                lines.append(f"**Suggestion:** {finding.suggestion}")
                lines.append("")

        return "\n".join(lines)

    def to_json(self) -> str:
        self.compute_summary()
        return self.model_dump_json(indent=2)


def _severity_badge(severity: Severity) -> str:
    badges = {
        Severity.CRITICAL: "[CRITICAL]",
        Severity.HIGH: "[HIGH]",
        Severity.MEDIUM: "[MEDIUM]",
        Severity.LOW: "[LOW]",
        Severity.INFO: "[INFO]",
    }
    return badges.get(severity, "[UNKNOWN]")


class BenchmarkResult(BaseModel):
    """Result of running the agent against a single benchmark test case."""

    test_case_id: str
    file_path: str
    expected_findings: list[str] = Field(default_factory=list)
    detected_findings: list[str] = Field(default_factory=list)
    false_positives: list[str] = Field(default_factory=list)
    missed_findings: list[str] = Field(default_factory=list)
    severity_matches: int = 0
    severity_total: int = 0
    review_duration_ms: float = 0

    @computed_field
    @property
    def detection_rate(self) -> float:
        if not self.expected_findings:
            return 1.0
        return len(self.detected_findings) / len(self.expected_findings)

    @computed_field
    @property
    def false_positive_rate(self) -> float:
        total_flagged = len(self.detected_findings) + len(self.false_positives)
        if total_flagged == 0:
            return 0.0
        return len(self.false_positives) / total_flagged

    @computed_field
    @property
    def severity_accuracy(self) -> float:
        if self.severity_total == 0:
            return 0.0
        return self.severity_matches / self.severity_total


class BenchmarkSuite(BaseModel):
    """Aggregated benchmark results across all test cases."""

    results: list[BenchmarkResult] = Field(default_factory=list)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    agent_version: str = "0.1.0"
    model_used: str = ""

    @computed_field
    @property
    def overall_detection_rate(self) -> float:
        if not self.results:
            return 0.0
        total_expected = sum(len(r.expected_findings) for r in self.results)
        total_detected = sum(len(r.detected_findings) for r in self.results)
        if total_expected == 0:
            return 0.0
        return total_detected / total_expected

    @computed_field
    @property
    def overall_false_positive_rate(self) -> float:
        if not self.results:
            return 0.0
        total_flagged = sum(
            len(r.detected_findings) + len(r.false_positives) for r in self.results
        )
        total_fp = sum(len(r.false_positives) for r in self.results)
        if total_flagged == 0:
            return 0.0
        return total_fp / total_flagged

    @computed_field
    @property
    def overall_severity_accuracy(self) -> float:
        if not self.results:
            return 0.0
        total_matches = sum(r.severity_matches for r in self.results)
        total_possible = sum(r.severity_total for r in self.results)
        if total_possible == 0:
            return 0.0
        return total_matches / total_possible

    @computed_field
    @property
    def score(self) -> float:
        """Score on the 1-10,000 scale.

        Formula: (detection × 4000) + ((1 - FP_rate) × 3000) + (severity_acc × 3000)
        Floor of 1 ensures the scale starts at 1, not 0.
        """
        raw = (
            self.overall_detection_rate * 4000
            + (1 - self.overall_false_positive_rate) * 3000
            + self.overall_severity_accuracy * 3000
        )
        return max(1.0, raw)

    def category_breakdown(self) -> dict[str, dict[str, float]]:
        cat_labels = {c.value for c in FindingCategory}
        dir_to_cat = {
            "logic_bugs": FindingCategory.LOGIC_BUG.value,
            "security_issues": FindingCategory.SECURITY.value,
            "error_handling": FindingCategory.ERROR_HANDLING.value,
            "concurrency": FindingCategory.CONCURRENCY.value,
        }
        categories: dict[str, list[BenchmarkResult]] = {}
        for r in self.results:
            cat = FindingCategory.LOGIC_BUG.value
            for part in r.test_case_id.split("/"):
                if part in dir_to_cat:
                    cat = dir_to_cat[part]
                    break
                if part in cat_labels:
                    cat = part
                    break
            categories.setdefault(cat, []).append(r)

        breakdown = {}
        for cat, results in categories.items():
            total_expected = sum(len(r.expected_findings) for r in results)
            total_detected = sum(len(r.detected_findings) for r in results)
            total_flagged = sum(
                len(r.detected_findings) + len(r.false_positives) for r in results
            )
            total_fp = sum(len(r.false_positives) for r in results)
            breakdown[cat] = {
                "detection_rate": total_detected / total_expected if total_expected else 0.0,
                "false_positive_rate": total_fp / total_flagged if total_flagged else 0.0,
                "count": len(results),
            }
        return breakdown
