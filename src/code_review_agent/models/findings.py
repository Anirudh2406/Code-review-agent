"""Data models for code review findings."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field


class Severity(str, Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class FindingCategory(str, Enum):
    LOGIC_BUG = "logic_bug"
    SECURITY = "security"
    ERROR_HANDLING = "error_handling"
    CONCURRENCY = "concurrency"
    PERFORMANCE = "performance"
    CODE_QUALITY = "code_quality"
    TYPE_SAFETY = "type_safety"
    BEST_PRACTICE = "best_practice"


class FindingSource(str, Enum):
    AST_ANALYSIS = "ast_analysis"
    RUFF = "ruff"
    BANDIT = "bandit"
    LLM_REVIEW = "llm_review"
    PATTERN_DETECTOR = "pattern_detector"


class Location(BaseModel):
    """Source location of a finding."""

    file: str
    start_line: int
    end_line: int | None = None
    column: int | None = None
    function_name: str | None = None
    class_name: str | None = None


class Finding(BaseModel):
    """A single code review finding."""

    id: str = Field(description="Unique identifier for deduplication (source:rule:location)")
    title: str
    description: str
    severity: Severity
    category: FindingCategory
    source: FindingSource
    location: Location
    code_snippet: str | None = None
    suggestion: str | None = Field(
        default=None, description="Suggested fix or improvement"
    )
    confidence: float = Field(
        default=1.0, ge=0.0, le=1.0, description="Confidence score for this finding"
    )
    rule_id: str | None = Field(
        default=None, description="Rule identifier from the source tool (e.g., ruff rule code)"
    )

    @property
    def dedup_key(self) -> str:
        loc = self.location
        return f"{self.source}:{self.category}:{loc.file}:{loc.start_line}"


class FunctionInfo(BaseModel):
    """Extracted information about a Python function."""

    name: str
    start_line: int
    end_line: int
    args: list[str] = Field(default_factory=list)
    return_annotation: str | None = None
    decorators: list[str] = Field(default_factory=list)
    docstring: str | None = None
    is_async: bool = False
    complexity: int = 0
    nested_depth: int = 0


class ClassInfo(BaseModel):
    """Extracted information about a Python class."""

    name: str
    start_line: int
    end_line: int
    bases: list[str] = Field(default_factory=list)
    methods: list[FunctionInfo] = Field(default_factory=list)
    decorators: list[str] = Field(default_factory=list)
    docstring: str | None = None


class ImportInfo(BaseModel):
    """Extracted import information."""

    module: str
    names: list[str] = Field(default_factory=list)
    is_from_import: bool = False
    line: int = 0


class CodeStructure(BaseModel):
    """Structural analysis of a Python file."""

    file_path: str
    total_lines: int
    functions: list[FunctionInfo] = Field(default_factory=list)
    classes: list[ClassInfo] = Field(default_factory=list)
    imports: list[ImportInfo] = Field(default_factory=list)
    global_variables: list[str] = Field(default_factory=list)
    has_type_annotations: bool = False
    has_docstrings: bool = False
