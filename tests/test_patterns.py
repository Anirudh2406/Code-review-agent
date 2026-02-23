"""Tests for pattern detectors."""

from code_review_agent.analyzers.patterns import detect_patterns
from code_review_agent.models.findings import FindingCategory, Severity


def test_mutable_default():
    source = '''
def add(item, items=[]):
    items.append(item)
    return items
'''
    findings = detect_patterns("test.py", source)
    mutable = [f for f in findings if "Mutable default" in f.title]
    assert len(mutable) == 1
    assert mutable[0].severity == Severity.HIGH
    assert mutable[0].category == FindingCategory.LOGIC_BUG


def test_bare_except():
    source = '''
try:
    x = 1
except:
    pass
'''
    findings = detect_patterns("test.py", source)
    bare = [f for f in findings if "Bare" in f.title]
    assert len(bare) == 1
    assert bare[0].severity == Severity.HIGH


def test_eval_detection():
    source = '''
result = eval(user_input)
'''
    findings = detect_patterns("test.py", source)
    evals = [f for f in findings if "eval" in f.title]
    assert len(evals) == 1
    assert evals[0].severity == Severity.CRITICAL
    assert evals[0].category == FindingCategory.SECURITY


def test_hardcoded_password():
    source = '''
password = "secret123"
'''
    findings = detect_patterns("test.py", source)
    secrets = [f for f in findings if "Hardcoded" in f.title]
    assert len(secrets) == 1
    assert secrets[0].severity == Severity.CRITICAL


def test_return_in_finally():
    source = '''
def foo():
    try:
        return 1
    finally:
        return 2
'''
    findings = detect_patterns("test.py", source)
    finals = [f for f in findings if "finally" in f.title]
    assert len(finals) == 1
    assert finals[0].severity == Severity.HIGH


def test_none_comparison():
    source = '''
if x == None:
    pass
'''
    findings = detect_patterns("test.py", source)
    nones = [f for f in findings if "None" in f.title and "==" in f.title]
    assert len(nones) == 1
    assert nones[0].severity == Severity.LOW


def test_unreachable_code():
    source = '''
def foo():
    return 1
    print("unreachable")
'''
    findings = detect_patterns("test.py", source)
    unreachable = [f for f in findings if "Unreachable" in f.title]
    assert len(unreachable) == 1


def test_empty_except():
    source = '''
try:
    x = 1
except ValueError:
    pass
'''
    findings = detect_patterns("test.py", source)
    empty = [f for f in findings if "Empty" in f.title]
    assert len(empty) == 1


def test_shadowed_builtin():
    source = '''
list = [1, 2, 3]
'''
    findings = detect_patterns("test.py", source)
    shadows = [f for f in findings if "shadow" in f.title.lower()]
    assert len(shadows) == 1


def test_clean_code_no_findings():
    source = '''
def add(a: int, b: int) -> int:
    """Add two numbers."""
    return a + b
'''
    findings = detect_patterns("test.py", source)
    assert len(findings) == 0
