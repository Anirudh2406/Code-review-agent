"""Tests for the AST analyzer module."""

from code_review_agent.analyzers.ast_analyzer import analyze_file


def test_analyze_empty_file():
    structure = analyze_file("empty.py", source="")
    assert structure.total_lines == 1
    assert structure.functions == []
    assert structure.classes == []


def test_analyze_function():
    source = '''
def greet(name: str) -> str:
    """Say hello."""
    return f"Hello, {name}!"
'''
    structure = analyze_file("test.py", source=source)
    assert len(structure.functions) == 1
    fn = structure.functions[0]
    assert fn.name == "greet"
    assert fn.return_annotation == "str"
    assert fn.docstring == "Say hello."
    assert fn.args == ["name"]
    assert structure.has_type_annotations is True
    assert structure.has_docstrings is True


def test_analyze_class():
    source = '''
class MyClass(Base):
    """A test class."""
    def method(self):
        pass
'''
    structure = analyze_file("test.py", source=source)
    assert len(structure.classes) == 1
    cls = structure.classes[0]
    assert cls.name == "MyClass"
    assert cls.bases == ["Base"]
    assert len(cls.methods) == 1
    assert cls.methods[0].name == "method"


def test_analyze_imports():
    source = '''
import os
from pathlib import Path
from typing import List, Optional
'''
    structure = analyze_file("test.py", source=source)
    assert len(structure.imports) == 3
    assert structure.imports[0].module == "os"
    assert structure.imports[0].is_from_import is False
    assert structure.imports[1].module == "pathlib"
    assert structure.imports[1].names == ["Path"]


def test_complexity():
    source = '''
def complex_function(data):
    for item in data:
        if item > 0:
            if item > 10:
                for sub in item:
                    if sub:
                        pass
'''
    structure = analyze_file("test.py", source=source)
    fn = structure.functions[0]
    assert fn.complexity > 3
    assert fn.nested_depth >= 3


def test_syntax_error_handling():
    source = "def broken(:\n    pass"
    structure = analyze_file("test.py", source=source)
    assert structure.total_lines == 2
    assert structure.functions == []


def test_async_function():
    source = '''
async def fetch_data(url: str):
    """Fetch data from URL."""
    pass
'''
    structure = analyze_file("test.py", source=source)
    assert len(structure.functions) == 1
    assert structure.functions[0].is_async is True
