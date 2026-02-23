"""Tests for structured output schemas and the validation layer."""

from __future__ import annotations

import logging

import pytest
from pydantic import ValidationError

from code_review_agent.models.findings import (
    Finding,
    FindingCategory,
    FindingSource,
    Location,
    Severity,
)
from code_review_agent.models.report import ReviewReport
from code_review_agent.schemas.agent_outputs import (
    DimensionScore,
    EvaluationResult,
    GeneratedCode,
    ImplementationPlan,
    RequirementExtraction,
)
from code_review_agent.schemas.validation import validate_with_retry


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_finding(**overrides) -> Finding:
    defaults = {
        "id": "test:logic_bug:file.py:1",
        "title": "Test finding",
        "description": "A test finding description that is long enough.",
        "severity": Severity.HIGH,
        "category": FindingCategory.LOGIC_BUG,
        "source": FindingSource.PATTERN_DETECTOR,
        "location": Location(file="file.py", start_line=1),
        "suggestion": "Fix it.",
        "confidence": 0.9,
    }
    defaults.update(overrides)
    return Finding(**defaults)


def _make_report(findings: list[Finding] | None = None) -> ReviewReport:
    report = ReviewReport(
        file_path="test.py",
        findings=findings or [],
    )
    report.compute_summary()
    return report


# ===================================================================
# RequirementExtraction tests
# ===================================================================

class TestRequirementExtraction:
    def test_valid_construction(self):
        r = RequirementExtraction(
            relevant_dimensions=["logic", "security"],
            source_patterns={"has_security_modules": True},
        )
        assert r.relevant_dimensions == ["logic", "security"]
        assert r.source_patterns["has_security_modules"] is True

    def test_empty_dimensions_allowed(self):
        r = RequirementExtraction(relevant_dimensions=[], source_patterns={})
        assert r.relevant_dimensions == []

    def test_default_source_patterns(self):
        r = RequirementExtraction(relevant_dimensions=["logic"])
        assert r.source_patterns == {}

    def test_serialization_roundtrip(self):
        r = RequirementExtraction(
            relevant_dimensions=["logic", "concurrency"],
            source_patterns={"has_async_constructs": True},
        )
        data = r.model_dump()
        r2 = RequirementExtraction.model_validate(data)
        assert r2 == r


# ===================================================================
# DimensionScore tests
# ===================================================================

class TestDimensionScore:
    def test_valid(self):
        ds = DimensionScore(
            score=75.0, finding_count=3, avg_confidence=0.9, has_suggestions=True,
        )
        assert ds.score == 75.0
        assert ds.finding_count == 3

    def test_score_bounds(self):
        with pytest.raises(ValidationError):
            DimensionScore(score=-1.0, finding_count=0, avg_confidence=0.0, has_suggestions=False)
        with pytest.raises(ValidationError):
            DimensionScore(score=101.0, finding_count=0, avg_confidence=0.0, has_suggestions=False)

    def test_confidence_bounds(self):
        with pytest.raises(ValidationError):
            DimensionScore(score=50.0, finding_count=1, avg_confidence=1.5, has_suggestions=False)

    def test_negative_finding_count_rejected(self):
        with pytest.raises(ValidationError):
            DimensionScore(score=50.0, finding_count=-1, avg_confidence=0.5, has_suggestions=False)


# ===================================================================
# EvaluationResult tests
# ===================================================================

class TestEvaluationResult:
    def test_valid(self):
        er = EvaluationResult(
            dimension_scores={
                "logic": DimensionScore(
                    score=80.0, finding_count=2, avg_confidence=0.85, has_suggestions=True,
                ),
            },
            overall_score=8000.0,
            weak_dimensions=[],
        )
        assert er.overall_score == 8000.0
        assert "logic" in er.dimension_scores

    def test_overall_score_floor(self):
        with pytest.raises(ValidationError):
            EvaluationResult(
                dimension_scores={}, overall_score=0.5, weak_dimensions=[],
            )

    def test_overall_score_ceiling(self):
        with pytest.raises(ValidationError):
            EvaluationResult(
                dimension_scores={}, overall_score=10_001.0, weak_dimensions=[],
            )

    def test_empty_result(self):
        er = EvaluationResult(
            dimension_scores={}, overall_score=1.0, weak_dimensions=[],
        )
        assert len(er.dimension_scores) == 0

    def test_serialization_roundtrip(self):
        er = EvaluationResult(
            dimension_scores={
                "security": DimensionScore(
                    score=45.0, finding_count=1, avg_confidence=0.7, has_suggestions=False,
                ),
            },
            overall_score=4500.0,
            weak_dimensions=["security"],
        )
        data = er.model_dump()
        er2 = EvaluationResult.model_validate(data)
        assert er2 == er


# ===================================================================
# ImplementationPlan tests
# ===================================================================

class TestImplementationPlan:
    def test_focused_rerun(self):
        ip = ImplementationPlan(
            weak_dimensions=["security", "logic"], strategy="focused_rerun",
        )
        assert ip.strategy == "focused_rerun"
        assert len(ip.weak_dimensions) == 2

    def test_converged(self):
        ip = ImplementationPlan(weak_dimensions=[], strategy="converged")
        assert ip.strategy == "converged"
        assert ip.weak_dimensions == []

    def test_missing_strategy_rejected(self):
        with pytest.raises(ValidationError):
            ImplementationPlan(weak_dimensions=[])


# ===================================================================
# GeneratedCode tests
# ===================================================================

class TestGeneratedCode:
    def test_with_findings(self):
        f = _make_finding()
        gc = GeneratedCode(findings=[f], dimension="logic", file_path="test.py")
        assert len(gc.findings) == 1
        assert gc.dimension == "logic"

    def test_empty_findings(self):
        gc = GeneratedCode(findings=[], dimension="security", file_path="test.py")
        assert gc.findings == []

    def test_with_raw_response(self):
        gc = GeneratedCode(
            findings=[], dimension="logic",
            file_path="test.py", raw_response='[{"title": "test"}]',
        )
        assert gc.raw_response is not None

    def test_missing_dimension_rejected(self):
        with pytest.raises(ValidationError):
            GeneratedCode(findings=[], file_path="test.py")


# ===================================================================
# validate_with_retry tests
# ===================================================================

class TestValidateWithRetry:
    def test_valid_data_passes(self):
        result = validate_with_retry(
            RequirementExtraction,
            {"relevant_dimensions": ["logic"]},
            context="test",
        )
        assert isinstance(result, RequirementExtraction)
        assert result.relevant_dimensions == ["logic"]

    def test_invalid_data_raises_after_retry(self):
        with pytest.raises(ValidationError):
            validate_with_retry(
                DimensionScore,
                {"score": 200.0, "finding_count": 0, "avg_confidence": 0.0, "has_suggestions": False},
                context="test",
            )

    def test_logs_warning_on_first_failure(self, caplog):
        with caplog.at_level(logging.WARNING):
            with pytest.raises(ValidationError):
                validate_with_retry(
                    DimensionScore,
                    {"score": -5.0, "finding_count": 0, "avg_confidence": 0.0, "has_suggestions": False},
                    context="test_context",
                )
        assert "Schema validation failed" in caplog.text
        assert "DimensionScore" in caplog.text
        assert "test_context" in caplog.text

    def test_logs_error_on_second_failure(self, caplog):
        with caplog.at_level(logging.ERROR):
            with pytest.raises(ValidationError):
                validate_with_retry(
                    EvaluationResult,
                    {"dimension_scores": {}, "overall_score": -1.0, "weak_dimensions": []},
                    context="eval",
                )
        assert "on retry" in caplog.text


# ===================================================================
# Integration: decompose → RequirementExtraction
# ===================================================================

class TestDecomposeIntegration:
    def test_returns_requirement_extraction(self):
        from code_review_agent.refinement.auto_refine import decompose

        source = 'import os\nos.system("ls")\n'
        result = decompose(source)
        assert isinstance(result, RequirementExtraction)
        assert "security" in result.relevant_dimensions
        assert "logic" in result.relevant_dimensions
        assert result.source_patterns.get("has_security_modules") is True

    def test_minimal_code(self):
        from code_review_agent.refinement.auto_refine import decompose

        result = decompose("x = 1")
        assert isinstance(result, RequirementExtraction)
        assert "logic" in result.relevant_dimensions

    def test_concurrency_detected(self):
        from code_review_agent.refinement.auto_refine import decompose

        source = "import threading\nlock = threading.Lock()\n"
        result = decompose(source)
        assert "concurrency" in result.relevant_dimensions

    def test_syntax_error_handled(self):
        from code_review_agent.refinement.auto_refine import decompose

        result = decompose("def broken(")
        assert isinstance(result, RequirementExtraction)


# ===================================================================
# Integration: evaluate → EvaluationResult
# ===================================================================

class TestEvaluateIntegration:
    def test_returns_evaluation_result(self):
        from code_review_agent.refinement.auto_refine import evaluate

        findings = [
            _make_finding(category=FindingCategory.LOGIC_BUG),
            _make_finding(
                id="test:security:file.py:5",
                category=FindingCategory.SECURITY,
                location=Location(file="file.py", start_line=5),
            ),
        ]
        report = _make_report(findings)
        result = evaluate(report, ["logic", "security"])
        assert isinstance(result, EvaluationResult)
        assert "logic" in result.dimension_scores
        assert "security" in result.dimension_scores
        assert result.overall_score >= 1.0

    def test_no_findings_yields_weak_dimensions(self):
        from code_review_agent.refinement.auto_refine import evaluate

        report = _make_report([])
        result = evaluate(report, ["logic", "security"])
        assert "logic" in result.weak_dimensions
        assert "security" in result.weak_dimensions

    def test_high_score_no_weak_dimensions(self):
        from code_review_agent.refinement.auto_refine import evaluate

        findings = [
            _make_finding(confidence=0.95),
            _make_finding(
                id="test:logic:file.py:2",
                location=Location(file="file.py", start_line=2),
                confidence=0.95,
            ),
            _make_finding(
                id="test:logic:file.py:3",
                location=Location(file="file.py", start_line=3),
                confidence=0.95,
            ),
        ]
        report = _make_report(findings)
        result = evaluate(report, ["logic"], threshold=5000)
        assert result.dimension_scores["logic"].score > 50.0


# ===================================================================
# Integration: plan → ImplementationPlan
# ===================================================================

class TestPlanIntegration:
    def test_returns_implementation_plan(self):
        from code_review_agent.refinement.auto_refine import plan

        evaluation = EvaluationResult(
            dimension_scores={
                "logic": DimensionScore(
                    score=30.0, finding_count=1, avg_confidence=0.5, has_suggestions=False,
                ),
            },
            overall_score=3000.0,
            weak_dimensions=["logic"],
        )
        result = plan(evaluation)
        assert isinstance(result, ImplementationPlan)
        assert result.strategy == "focused_rerun"
        assert "logic" in result.weak_dimensions

    def test_converged_plan(self):
        from code_review_agent.refinement.auto_refine import plan

        evaluation = EvaluationResult(
            dimension_scores={
                "logic": DimensionScore(
                    score=95.0, finding_count=5, avg_confidence=0.9, has_suggestions=True,
                ),
            },
            overall_score=9500.0,
            weak_dimensions=[],
        )
        result = plan(evaluation)
        assert result.strategy == "converged"
        assert result.weak_dimensions == []
