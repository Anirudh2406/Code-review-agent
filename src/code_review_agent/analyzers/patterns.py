"""Known Python bug pattern detectors using AST analysis."""

from __future__ import annotations

import ast

from ..models.findings import Finding, FindingCategory, FindingSource, Location, Severity


def detect_patterns(file_path: str, source: str) -> list[Finding]:
    """Run all pattern detectors on the source code."""
    try:
        tree = ast.parse(source, filename=file_path)
    except SyntaxError:
        return []

    findings: list[Finding] = []
    detectors = [
        _detect_mutable_default_args,
        _detect_bare_except,
        _detect_broad_except,
        _detect_assert_in_non_test,
        _detect_eval_exec,
        _detect_hardcoded_passwords,
        _detect_unused_variables,
        _detect_return_in_finally,
        _detect_shadowed_builtins,
        _detect_comparison_to_none_bool,
        _detect_unreachable_code,
        _detect_empty_except,
    ]
    for detector in detectors:
        findings.extend(detector(file_path, tree, source))
    return findings


def _detect_mutable_default_args(
    file_path: str, tree: ast.Module, source: str
) -> list[Finding]:
    findings = []
    mutable_types = (ast.List, ast.Dict, ast.Set, ast.Call)

    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for default in node.args.defaults + node.args.kw_defaults:
            if default is None:
                continue
            if isinstance(default, mutable_types):
                findings.append(
                    Finding(
                        id=f"pattern:mutable_default:{file_path}:{node.lineno}",
                        title=f"Mutable default argument in `{node.name}`",
                        description=(
                            f"Function `{node.name}` uses a mutable default argument "
                            f"(`{ast.unparse(default)}`). This is shared between calls "
                            f"and leads to unexpected behavior."
                        ),
                        severity=Severity.HIGH,
                        category=FindingCategory.LOGIC_BUG,
                        source=FindingSource.PATTERN_DETECTOR,
                        location=Location(
                            file=file_path,
                            start_line=node.lineno,
                            function_name=node.name,
                        ),
                        suggestion="Use `None` as default and create the mutable object inside the function body.",
                        confidence=1.0,
                    )
                )
    return findings


def _detect_bare_except(
    file_path: str, tree: ast.Module, source: str
) -> list[Finding]:
    findings = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler) and node.type is None:
            findings.append(
                Finding(
                    id=f"pattern:bare_except:{file_path}:{node.lineno}",
                    title="Bare `except:` clause",
                    description=(
                        "A bare `except:` clause catches all exceptions including "
                        "`SystemExit`, `KeyboardInterrupt`, and `GeneratorExit`, "
                        "making it impossible to interrupt the program."
                    ),
                    severity=Severity.HIGH,
                    category=FindingCategory.ERROR_HANDLING,
                    source=FindingSource.PATTERN_DETECTOR,
                    location=Location(file=file_path, start_line=node.lineno),
                    suggestion="Use `except Exception:` to avoid catching system-level exceptions.",
                    confidence=1.0,
                )
            )
    return findings


def _detect_broad_except(
    file_path: str, tree: ast.Module, source: str
) -> list[Finding]:
    findings = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.ExceptHandler):
            continue
        if node.type is None:
            continue
        if isinstance(node.type, ast.Name) and node.type.id == "Exception":
            body_has_raise = any(isinstance(n, ast.Raise) for n in ast.walk(node))
            body_has_log = any(
                isinstance(n, ast.Call)
                and isinstance(n.func, ast.Attribute)
                and n.func.attr in ("error", "exception", "warning", "critical")
                for n in ast.walk(node)
            )
            if not body_has_raise and not body_has_log:
                findings.append(
                    Finding(
                        id=f"pattern:broad_except:{file_path}:{node.lineno}",
                        title="Broad `except Exception` without re-raise or logging",
                        description=(
                            "Catching `Exception` without re-raising or logging silently "
                            "swallows errors and makes debugging very difficult."
                        ),
                        severity=Severity.MEDIUM,
                        category=FindingCategory.ERROR_HANDLING,
                        source=FindingSource.PATTERN_DETECTOR,
                        location=Location(file=file_path, start_line=node.lineno),
                        suggestion="Either re-raise the exception, log it, or catch a more specific exception type.",
                        confidence=0.85,
                    )
                )
    return findings


def _detect_assert_in_non_test(
    file_path: str, tree: ast.Module, source: str
) -> list[Finding]:
    if "test" in file_path.lower():
        return []
    findings = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Assert):
            findings.append(
                Finding(
                    id=f"pattern:assert_in_prod:{file_path}:{node.lineno}",
                    title="`assert` used in non-test code",
                    description=(
                        "`assert` statements are removed when Python runs with "
                        "optimization (`-O` flag). Do not use them for runtime validation."
                    ),
                    severity=Severity.MEDIUM,
                    category=FindingCategory.LOGIC_BUG,
                    source=FindingSource.PATTERN_DETECTOR,
                    location=Location(file=file_path, start_line=node.lineno),
                    suggestion="Replace with an explicit `if` check and raise an appropriate exception.",
                    confidence=0.9,
                )
            )
    return findings


def _detect_eval_exec(
    file_path: str, tree: ast.Module, source: str
) -> list[Finding]:
    findings = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id in ("eval", "exec"):
                findings.append(
                    Finding(
                        id=f"pattern:{node.func.id}:{file_path}:{node.lineno}",
                        title=f"Use of `{node.func.id}()` — code injection risk",
                        description=(
                            f"`{node.func.id}()` executes arbitrary code and is a major "
                            f"security vulnerability if the input is user-controlled."
                        ),
                        severity=Severity.CRITICAL,
                        category=FindingCategory.SECURITY,
                        source=FindingSource.PATTERN_DETECTOR,
                        location=Location(file=file_path, start_line=node.lineno),
                        suggestion=f"Avoid `{node.func.id}()`. Use `ast.literal_eval()` for safe evaluation of literals, or redesign the logic.",
                        confidence=0.95,
                    )
                )
    return findings


def _detect_hardcoded_passwords(
    file_path: str, tree: ast.Module, source: str
) -> list[Finding]:
    findings = []
    sensitive_names = {"password", "passwd", "secret", "api_key", "apikey", "token", "auth_token"}

    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and isinstance(node.value, ast.Constant):
                    if isinstance(node.value.value, str) and len(node.value.value) > 0:
                        if target.id.lower() in sensitive_names:
                            findings.append(
                                Finding(
                                    id=f"pattern:hardcoded_secret:{file_path}:{node.lineno}",
                                    title=f"Hardcoded secret in `{target.id}`",
                                    description=(
                                        f"Variable `{target.id}` appears to contain a hardcoded "
                                        f"secret. This is a security risk if committed to version control."
                                    ),
                                    severity=Severity.CRITICAL,
                                    category=FindingCategory.SECURITY,
                                    source=FindingSource.PATTERN_DETECTOR,
                                    location=Location(file=file_path, start_line=node.lineno),
                                    suggestion="Use environment variables or a secrets manager instead.",
                                    confidence=0.9,
                                )
                            )
    return findings


def _detect_unused_variables(
    file_path: str, tree: ast.Module, source: str
) -> list[Finding]:
    """Detect variables assigned but never read within a function scope."""
    findings = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        assigned: dict[str, int] = {}
        loaded: set[str] = set()
        for child in ast.walk(node):
            if isinstance(child, ast.Name):
                if isinstance(child.ctx, ast.Store):
                    if child.id not in assigned and not child.id.startswith("_"):
                        assigned[child.id] = child.lineno
                elif isinstance(child.ctx, ast.Load):
                    loaded.add(child.id)

        arg_names = {a.arg for a in node.args.args + node.args.kwonlyargs}
        if node.args.vararg:
            arg_names.add(node.args.vararg.arg)
        if node.args.kwarg:
            arg_names.add(node.args.kwarg.arg)

        for var, line in assigned.items():
            if var not in loaded and var not in arg_names:
                findings.append(
                    Finding(
                        id=f"pattern:unused_var:{file_path}:{line}:{var}",
                        title=f"Unused variable `{var}`",
                        description=f"Variable `{var}` is assigned on line {line} but never used in `{node.name}`.",
                        severity=Severity.LOW,
                        category=FindingCategory.CODE_QUALITY,
                        source=FindingSource.PATTERN_DETECTOR,
                        location=Location(
                            file=file_path,
                            start_line=line,
                            function_name=node.name,
                        ),
                        suggestion=f"Remove `{var}` or prefix with `_` if intentionally unused.",
                        confidence=0.8,
                    )
                )
    return findings


def _detect_return_in_finally(
    file_path: str, tree: ast.Module, source: str
) -> list[Finding]:
    findings = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Try):
            continue
        for child in node.finalbody:
            if isinstance(child, ast.Return):
                findings.append(
                    Finding(
                        id=f"pattern:return_in_finally:{file_path}:{child.lineno}",
                        title="`return` inside `finally` block",
                        description=(
                            "A `return` in a `finally` block silently swallows any exception "
                            "that was being propagated, hiding errors."
                        ),
                        severity=Severity.HIGH,
                        category=FindingCategory.ERROR_HANDLING,
                        source=FindingSource.PATTERN_DETECTOR,
                        location=Location(file=file_path, start_line=child.lineno),
                        suggestion="Move the `return` out of the `finally` block.",
                        confidence=1.0,
                    )
                )
    return findings


def _detect_shadowed_builtins(
    file_path: str, tree: ast.Module, source: str
) -> list[Finding]:
    builtins_to_check = {
        "list", "dict", "set", "tuple", "str", "int", "float", "bool",
        "type", "id", "input", "print", "len", "range", "map", "filter",
        "open", "file", "dir", "help", "sum", "min", "max", "abs",
    }
    findings = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.name in builtins_to_check:
                findings.append(
                    Finding(
                        id=f"pattern:shadow_builtin:{file_path}:{node.lineno}:{node.name}",
                        title=f"Function `{node.name}` shadows a Python builtin",
                        description=f"Defining `{node.name}` shadows the builtin `{node.name}()`, which can cause confusing behavior.",
                        severity=Severity.MEDIUM,
                        category=FindingCategory.CODE_QUALITY,
                        source=FindingSource.PATTERN_DETECTOR,
                        location=Location(file=file_path, start_line=node.lineno, function_name=node.name),
                        suggestion=f"Rename the function to avoid shadowing the builtin `{node.name}`.",
                        confidence=0.95,
                    )
                )
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id in builtins_to_check:
                    findings.append(
                        Finding(
                            id=f"pattern:shadow_builtin:{file_path}:{node.lineno}:{target.id}",
                            title=f"Variable `{target.id}` shadows a Python builtin",
                            description=f"Assigning to `{target.id}` shadows the builtin `{target.id}()` in this scope.",
                            severity=Severity.LOW,
                            category=FindingCategory.CODE_QUALITY,
                            source=FindingSource.PATTERN_DETECTOR,
                            location=Location(file=file_path, start_line=node.lineno),
                            suggestion=f"Use a different name to avoid shadowing `{target.id}`.",
                            confidence=0.85,
                        )
                    )
    return findings


def _detect_comparison_to_none_bool(
    file_path: str, tree: ast.Module, source: str
) -> list[Finding]:
    findings = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Compare):
            continue
        for op, comparator in zip(node.ops, node.comparators):
            if isinstance(op, (ast.Eq, ast.NotEq)):
                if isinstance(comparator, ast.Constant) and comparator.value is None:
                    op_text = "==" if isinstance(op, ast.Eq) else "!="
                    is_text = "is" if isinstance(op, ast.Eq) else "is not"
                    findings.append(
                        Finding(
                            id=f"pattern:none_comparison:{file_path}:{node.lineno}",
                            title=f"Comparison to `None` using `{op_text}` instead of `{is_text}`",
                            description=f"Use `{is_text} None` instead of `{op_text} None`. Identity checks are more correct and faster.",
                            severity=Severity.LOW,
                            category=FindingCategory.BEST_PRACTICE,
                            source=FindingSource.PATTERN_DETECTOR,
                            location=Location(file=file_path, start_line=node.lineno),
                            suggestion=f"Replace `{op_text} None` with `{is_text} None`.",
                            confidence=1.0,
                        )
                    )
                elif isinstance(comparator, ast.Constant) and isinstance(comparator.value, bool):
                    findings.append(
                        Finding(
                            id=f"pattern:bool_comparison:{file_path}:{node.lineno}",
                            title="Explicit comparison to `True`/`False`",
                            description="Comparing explicitly to `True` or `False` is non-Pythonic. Use truthiness directly.",
                            severity=Severity.INFO,
                            category=FindingCategory.BEST_PRACTICE,
                            source=FindingSource.PATTERN_DETECTOR,
                            location=Location(file=file_path, start_line=node.lineno),
                            suggestion="Use `if x:` instead of `if x == True:`.",
                            confidence=0.9,
                        )
                    )
    return findings


def _detect_unreachable_code(
    file_path: str, tree: ast.Module, source: str
) -> list[Finding]:
    findings = []
    terminal_stmts = (ast.Return, ast.Raise, ast.Break, ast.Continue)

    for node in ast.walk(tree):
        body: list[ast.stmt] | None = None
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            body = node.body
        elif isinstance(node, (ast.If, ast.While, ast.For)):
            body = node.body

        if body is None:
            continue
        for i, stmt in enumerate(body):
            if isinstance(stmt, terminal_stmts) and i < len(body) - 1:
                next_stmt = body[i + 1]
                findings.append(
                    Finding(
                        id=f"pattern:unreachable:{file_path}:{next_stmt.lineno}",
                        title="Unreachable code detected",
                        description=f"Code on line {next_stmt.lineno} is unreachable because of `{type(stmt).__name__.lower()}` on line {stmt.lineno}.",
                        severity=Severity.MEDIUM,
                        category=FindingCategory.LOGIC_BUG,
                        source=FindingSource.PATTERN_DETECTOR,
                        location=Location(file=file_path, start_line=next_stmt.lineno),
                        confidence=1.0,
                    )
                )
                break
    return findings


def _detect_empty_except(
    file_path: str, tree: ast.Module, source: str
) -> list[Finding]:
    findings = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.ExceptHandler):
            continue
        if len(node.body) == 1 and isinstance(node.body[0], ast.Pass):
            findings.append(
                Finding(
                    id=f"pattern:empty_except:{file_path}:{node.lineno}",
                    title="Empty `except` block (just `pass`)",
                    description="An `except` block that only contains `pass` silently ignores errors.",
                    severity=Severity.HIGH,
                    category=FindingCategory.ERROR_HANDLING,
                    source=FindingSource.PATTERN_DETECTOR,
                    location=Location(file=file_path, start_line=node.lineno),
                    suggestion="Log the exception or handle it explicitly. Use `contextlib.suppress()` if intentional.",
                    confidence=0.95,
                )
            )
    return findings
