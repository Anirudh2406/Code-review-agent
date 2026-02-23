"""Tests for the LangGraph pipeline (static-only mode)."""

from code_review_agent.agent.graph import review_file_no_llm


def test_review_clean_code():
    source = '''
def add(a: int, b: int) -> int:
    """Add two numbers."""
    return a + b
'''
    report = review_file_no_llm("clean.py", source=source)
    critical = [f for f in report.findings if f.severity.value == "critical"]
    assert len(critical) == 0


def test_review_buggy_code():
    source = '''
def process(items=[]):
    items.append(1)
    return items

password = "secret"

try:
    x = 1/0
except:
    pass
'''
    report = review_file_no_llm("buggy.py", source=source)
    assert len(report.findings) > 0
    assert report.summary.total_findings > 0
    assert report.summary.risk_score > 0

    severities = {f.severity.value for f in report.findings}
    assert "critical" in severities or "high" in severities


def test_review_generates_markdown():
    source = '''
eval(user_input)
'''
    report = review_file_no_llm("test.py", source=source)
    md = report.to_markdown()
    assert "# Code Review Report" in md
    assert "CRITICAL" in md or "HIGH" in md


def test_review_generates_json():
    source = '''
x = eval("1+1")
'''
    report = review_file_no_llm("test.py", source=source)
    json_str = report.to_json()
    assert "findings" in json_str
    assert "severity" in json_str


def test_report_duration():
    source = "x = 1"
    report = review_file_no_llm("test.py", source=source)
    assert report.review_duration_ms is not None
    assert report.review_duration_ms > 0
