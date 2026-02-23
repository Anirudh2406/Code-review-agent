"""Static analysis node — runs ruff and bandit on the source code."""

from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path

from ...models.findings import (
    Finding,
    FindingCategory,
    FindingSource,
    Location,
    Severity,
)
from ..state import ReviewState

_RUFF_SEVERITY_MAP = {
    "E": Severity.MEDIUM,   # pycodestyle errors
    "W": Severity.LOW,      # pycodestyle warnings
    "F": Severity.HIGH,     # pyflakes
    "I": Severity.LOW,      # isort
    "N": Severity.LOW,      # pep8-naming
    "UP": Severity.LOW,     # pyupgrade
    "S": Severity.HIGH,     # flake8-bandit
    "B": Severity.MEDIUM,   # flake8-bugbear
    "A": Severity.LOW,      # flake8-builtins
    "C4": Severity.LOW,     # flake8-comprehensions
    "SIM": Severity.LOW,    # flake8-simplify
}

_BANDIT_SEVERITY_MAP = {
    "HIGH": Severity.HIGH,
    "MEDIUM": Severity.MEDIUM,
    "LOW": Severity.LOW,
}


def static_analysis_node(state: ReviewState) -> ReviewState:
    """Run ruff and bandit, collecting structured findings."""
    source = state["source_code"]
    file_path = state["file_path"]

    findings: list[Finding] = []

    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".py", delete=False
    ) as tmp:
        tmp.write(source)
        tmp_path = Path(tmp.name)

    try:
        findings.extend(_run_ruff(tmp_path, file_path))
        findings.extend(_run_bandit(tmp_path, file_path))
    finally:
        tmp_path.unlink(missing_ok=True)

    return {**state, "static_findings": findings}


def _run_ruff(tmp_path: Path, original_path: str) -> list[Finding]:
    try:
        result = subprocess.run(
            ["ruff", "check", "--output-format=json", "--select=ALL", str(tmp_path)],
            capture_output=True,
            text=True,
            timeout=30,
        )
    except (subprocess.TimeoutExpired, FileNotFoundError):
        return []

    if not result.stdout.strip():
        return []

    findings = []
    try:
        issues = json.loads(result.stdout)
    except json.JSONDecodeError:
        return []

    for issue in issues:
        code = issue.get("code", "")
        prefix = ""
        for p in sorted(_RUFF_SEVERITY_MAP.keys(), key=len, reverse=True):
            if code.startswith(p):
                prefix = p
                break
        severity = _RUFF_SEVERITY_MAP.get(prefix, Severity.LOW)

        loc = issue.get("location", {})
        end_loc = issue.get("end_location", {})

        findings.append(
            Finding(
                id=f"ruff:{code}:{original_path}:{loc.get('row', 0)}",
                title=f"Ruff {code}: {issue.get('message', '')}",
                description=issue.get("message", ""),
                severity=severity,
                category=_ruff_category(code),
                source=FindingSource.RUFF,
                location=Location(
                    file=original_path,
                    start_line=loc.get("row", 0),
                    end_line=end_loc.get("row"),
                    column=loc.get("column"),
                ),
                rule_id=code,
                confidence=1.0,
            )
        )
    return findings


def _run_bandit(tmp_path: Path, original_path: str) -> list[Finding]:
    try:
        result = subprocess.run(
            ["bandit", "-f", "json", "-q", str(tmp_path)],
            capture_output=True,
            text=True,
            timeout=30,
        )
    except (subprocess.TimeoutExpired, FileNotFoundError):
        return []

    output = result.stdout.strip()
    if not output:
        return []

    findings = []
    try:
        data = json.loads(output)
    except json.JSONDecodeError:
        return []

    for issue in data.get("results", []):
        severity = _BANDIT_SEVERITY_MAP.get(
            issue.get("issue_severity", "LOW"), Severity.LOW
        )
        findings.append(
            Finding(
                id=f"bandit:{issue.get('test_id', '')}:{original_path}:{issue.get('line_number', 0)}",
                title=f"Bandit {issue.get('test_id', '')}: {issue.get('issue_text', '')}",
                description=issue.get("issue_text", ""),
                severity=severity,
                category=FindingCategory.SECURITY,
                source=FindingSource.BANDIT,
                location=Location(
                    file=original_path,
                    start_line=issue.get("line_number", 0),
                    end_line=issue.get("end_col_offset"),
                ),
                rule_id=issue.get("test_id"),
                confidence=issue.get("issue_confidence", "HIGH") == "HIGH" and 0.95 or 0.7,
                code_snippet=issue.get("code", ""),
            )
        )
    return findings


def _ruff_category(code: str) -> FindingCategory:
    if code.startswith("S"):
        return FindingCategory.SECURITY
    if code.startswith("F"):
        return FindingCategory.LOGIC_BUG
    if code.startswith("B"):
        return FindingCategory.LOGIC_BUG
    if code.startswith(("E", "W", "I", "N", "UP", "C4", "SIM")):
        return FindingCategory.CODE_QUALITY
    return FindingCategory.CODE_QUALITY
