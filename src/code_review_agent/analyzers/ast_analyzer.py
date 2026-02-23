"""Deep AST inspection utilities for Python code analysis."""

from __future__ import annotations

import ast
import textwrap

from ..models.findings import (
    ClassInfo,
    CodeStructure,
    FunctionInfo,
    ImportInfo,
)


def analyze_file(file_path: str, source: str | None = None) -> CodeStructure:
    """Parse a Python file and extract its structural information."""
    if source is None:
        with open(file_path) as f:
            source = f.read()

    try:
        tree = ast.parse(source, filename=file_path)
    except SyntaxError:
        return CodeStructure(
            file_path=file_path,
            total_lines=source.count("\n") + 1,
        )

    functions = []
    classes = []
    imports = []
    global_vars: list[str] = []
    has_annotations = False
    has_docstrings = False

    for node in ast.iter_child_nodes(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            func = _extract_function(node, source)
            functions.append(func)
            if func.return_annotation:
                has_annotations = True
            if func.docstring:
                has_docstrings = True

        elif isinstance(node, ast.ClassDef):
            cls = _extract_class(node, source)
            classes.append(cls)
            if cls.docstring:
                has_docstrings = True

        elif isinstance(node, ast.Import):
            for alias in node.names:
                imports.append(
                    ImportInfo(module=alias.name, is_from_import=False, line=node.lineno)
                )

        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            names = [alias.name for alias in node.names]
            imports.append(
                ImportInfo(module=module, names=names, is_from_import=True, line=node.lineno)
            )

        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            for target in _assign_targets(node):
                if isinstance(target, ast.Name):
                    global_vars.append(target.id)
                    if isinstance(node, ast.AnnAssign):
                        has_annotations = True

    return CodeStructure(
        file_path=file_path,
        total_lines=source.count("\n") + 1,
        functions=functions,
        classes=classes,
        imports=imports,
        global_variables=global_vars,
        has_type_annotations=has_annotations,
        has_docstrings=has_docstrings,
    )


def get_function_source(source: str, func: FunctionInfo) -> str:
    """Extract the source code of a function from the file source."""
    lines = source.splitlines()
    return "\n".join(lines[func.start_line - 1 : func.end_line])


def _extract_function(
    node: ast.FunctionDef | ast.AsyncFunctionDef, source: str
) -> FunctionInfo:
    args = []
    for arg in node.args.args:
        args.append(arg.arg)
    for arg in node.args.kwonlyargs:
        args.append(arg.arg)
    if node.args.vararg:
        args.append(f"*{node.args.vararg.arg}")
    if node.args.kwarg:
        args.append(f"**{node.args.kwarg.arg}")

    return_annotation = None
    if node.returns:
        return_annotation = ast.unparse(node.returns)

    decorators = [ast.unparse(d) for d in node.decorator_list]
    docstring = ast.get_docstring(node)

    return FunctionInfo(
        name=node.name,
        start_line=node.lineno,
        end_line=node.end_lineno or node.lineno,
        args=args,
        return_annotation=return_annotation,
        decorators=decorators,
        docstring=docstring,
        is_async=isinstance(node, ast.AsyncFunctionDef),
        complexity=_cyclomatic_complexity(node),
        nested_depth=_max_nesting_depth(node),
    )


def _extract_class(node: ast.ClassDef, source: str) -> ClassInfo:
    bases = [ast.unparse(b) for b in node.bases]
    decorators = [ast.unparse(d) for d in node.decorator_list]
    docstring = ast.get_docstring(node)

    methods = []
    for item in node.body:
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
            methods.append(_extract_function(item, source))

    return ClassInfo(
        name=node.name,
        start_line=node.lineno,
        end_line=node.end_lineno or node.lineno,
        bases=bases,
        methods=methods,
        decorators=decorators,
        docstring=docstring,
    )


def _cyclomatic_complexity(node: ast.AST) -> int:
    """Calculate McCabe cyclomatic complexity for a node."""
    complexity = 1
    for child in ast.walk(node):
        if isinstance(child, (ast.If, ast.While, ast.For, ast.AsyncFor)):
            complexity += 1
        elif isinstance(child, ast.ExceptHandler):
            complexity += 1
        elif isinstance(child, ast.BoolOp):
            complexity += len(child.values) - 1
        elif isinstance(child, ast.Assert):
            complexity += 1
        elif isinstance(child, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            complexity += sum(1 for _ in child.generators)
    return complexity


def _max_nesting_depth(node: ast.AST, current: int = 0) -> int:
    """Calculate the maximum nesting depth of control flow."""
    nesting_nodes = (ast.If, ast.While, ast.For, ast.AsyncFor, ast.With, ast.AsyncWith, ast.Try)
    max_depth = current
    for child in ast.iter_child_nodes(node):
        if isinstance(child, nesting_nodes):
            depth = _max_nesting_depth(child, current + 1)
            max_depth = max(max_depth, depth)
        else:
            depth = _max_nesting_depth(child, current)
            max_depth = max(max_depth, depth)
    return max_depth


def _assign_targets(node: ast.Assign | ast.AnnAssign) -> list[ast.expr]:
    if isinstance(node, ast.AnnAssign):
        return [node.target] if node.target else []
    return list(node.targets)


def extract_code_context(source: str, line: int, context_lines: int = 3) -> str:
    """Extract code around a specific line for context."""
    lines = source.splitlines()
    start = max(0, line - 1 - context_lines)
    end = min(len(lines), line + context_lines)
    snippet_lines = lines[start:end]
    return textwrap.dedent("\n".join(snippet_lines))
