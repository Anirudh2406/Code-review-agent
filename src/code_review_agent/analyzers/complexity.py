"""Cyclomatic and cognitive complexity calculators."""

from __future__ import annotations

import ast

from ..models.findings import Finding, FindingCategory, FindingSource, Location, Severity


def check_complexity(file_path: str, source: str, max_cyclomatic: int = 10, max_cognitive: int = 15) -> list[Finding]:
    """Scan for functions with excessive complexity."""
    try:
        tree = ast.parse(source, filename=file_path)
    except SyntaxError:
        return []

    findings: list[Finding] = []

    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue

        cc = _cyclomatic(node)
        cog = _cognitive(node)
        class_name = _enclosing_class(tree, node)

        if cc > max_cyclomatic:
            findings.append(
                Finding(
                    id=f"complexity:cyclomatic:{file_path}:{node.lineno}",
                    title=f"High cyclomatic complexity in `{node.name}` ({cc})",
                    description=(
                        f"Function `{node.name}` has a cyclomatic complexity of {cc}, "
                        f"exceeding the threshold of {max_cyclomatic}. "
                        f"Consider breaking it into smaller functions."
                    ),
                    severity=Severity.MEDIUM if cc <= 20 else Severity.HIGH,
                    category=FindingCategory.CODE_QUALITY,
                    source=FindingSource.AST_ANALYSIS,
                    location=Location(
                        file=file_path,
                        start_line=node.lineno,
                        end_line=node.end_lineno,
                        function_name=node.name,
                        class_name=class_name,
                    ),
                    confidence=1.0,
                )
            )

        if cog > max_cognitive:
            findings.append(
                Finding(
                    id=f"complexity:cognitive:{file_path}:{node.lineno}",
                    title=f"High cognitive complexity in `{node.name}` ({cog})",
                    description=(
                        f"Function `{node.name}` has a cognitive complexity of {cog}, "
                        f"exceeding the threshold of {max_cognitive}. "
                        f"The function is hard to understand. Simplify the control flow."
                    ),
                    severity=Severity.MEDIUM if cog <= 25 else Severity.HIGH,
                    category=FindingCategory.CODE_QUALITY,
                    source=FindingSource.AST_ANALYSIS,
                    location=Location(
                        file=file_path,
                        start_line=node.lineno,
                        end_line=node.end_lineno,
                        function_name=node.name,
                        class_name=class_name,
                    ),
                    confidence=1.0,
                )
            )

    return findings


def _cyclomatic(node: ast.AST) -> int:
    complexity = 1
    for child in ast.walk(node):
        if isinstance(child, (ast.If, ast.While, ast.For, ast.AsyncFor)):
            complexity += 1
        elif isinstance(child, ast.ExceptHandler):
            complexity += 1
        elif isinstance(child, ast.BoolOp):
            complexity += len(child.values) - 1
        elif isinstance(child, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            complexity += sum(1 for _ in child.generators)
    return complexity


def _cognitive(node: ast.AST) -> int:
    """Cognitive complexity: penalizes nesting and breaks in linear flow."""
    return _cognitive_walk(node, nesting=0)


def _cognitive_walk(node: ast.AST, nesting: int) -> int:
    total = 0
    incrementing = (ast.If, ast.While, ast.For, ast.AsyncFor)
    for child in ast.iter_child_nodes(node):
        if isinstance(child, incrementing):
            total += 1 + nesting
            total += _cognitive_walk(child, nesting + 1)
        elif isinstance(child, ast.BoolOp):
            total += len(child.values) - 1
            total += _cognitive_walk(child, nesting)
        elif isinstance(child, ast.ExceptHandler):
            total += 1 + nesting
            total += _cognitive_walk(child, nesting + 1)
        elif isinstance(child, (ast.Break, ast.Continue)):
            total += 1
        elif isinstance(child, ast.Lambda):
            total += _cognitive_walk(child, nesting + 1)
        else:
            total += _cognitive_walk(child, nesting)
    return total


def _enclosing_class(tree: ast.AST, target: ast.AST) -> str | None:
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            for child in ast.iter_child_nodes(node):
                if child is target:
                    return node.name
    return None
