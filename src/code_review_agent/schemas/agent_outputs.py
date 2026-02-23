"""Pydantic models for every agent stage output.

Each model is the *single source of truth* for what a stage returns.
All consumers must type-hint against these — never raw dicts.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from ..models.findings import Finding


class RequirementExtraction(BaseModel):
    """Output of the Decomposer stage.

    Identifies which review dimensions are relevant to the source code
    and records which source-level patterns triggered each dimension.
    """

    relevant_dimensions: list[str] = Field(
        description="Sorted dimension names relevant to this source (e.g. 'security', 'logic')",
    )
    source_patterns: dict[str, bool] = Field(
        default_factory=dict,
        description="Boolean flags for detected source patterns",
    )


class DimensionScore(BaseModel):
    """Per-dimension quality score produced by the Evaluator."""

    score: float = Field(ge=0.0, le=100.0)
    finding_count: int = Field(ge=0)
    avg_confidence: float = Field(ge=0.0, le=1.0)
    has_suggestions: bool


class EvaluationResult(BaseModel):
    """Output of the Evaluator stage.

    Contains per-dimension scores, an overall composite score (1–10,000),
    and the list of dimensions that fell below the per-dimension threshold.
    """

    dimension_scores: dict[str, DimensionScore] = Field(default_factory=dict)
    overall_score: float = Field(ge=1.0, le=10_000.0)
    weak_dimensions: list[str] = Field(default_factory=list)


class ImplementationPlan(BaseModel):
    """Output of the Planner stage.

    Declares which weak dimensions to re-review and the chosen strategy.
    """

    weak_dimensions: list[str] = Field(default_factory=list)
    strategy: str = Field(
        description="One of: focused_rerun, converged, no_weak_dims",
    )


class GeneratedCode(BaseModel):
    """Output of the Coder stage (focused LLM re-review).

    Wraps the newly generated findings for a single dimension.
    """

    findings: list[Finding] = Field(default_factory=list)
    dimension: str = Field(description="The review dimension that was targeted")
    file_path: str
    raw_response: str | None = Field(
        default=None,
        description="Raw LLM response text (kept for debugging / audit)",
    )
