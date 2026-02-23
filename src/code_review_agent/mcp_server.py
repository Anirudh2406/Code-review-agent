"""MCP server exposing code review tools for Cursor integration."""

from __future__ import annotations

from pathlib import Path

from mcp.server.fastmcp import FastMCP

from .agent.graph import review_file, review_file_no_llm

mcp = FastMCP(
    "code-review-agent",
    version="0.1.0",
    description="AI-powered Python code review agent",
)


@mcp.tool()
def review_python_file(file_path: str, skip_llm: bool = False) -> str:
    """Review a Python file for bugs, security issues, and code quality problems.

    Args:
        file_path: Absolute or relative path to the Python file to review.
        skip_llm: If True, skip the LLM review and only run static analysis.
    """
    path = Path(file_path)
    if not path.exists():
        return f"Error: File not found: {file_path}"
    if not path.suffix == ".py":
        return f"Error: Not a Python file: {file_path}"

    if skip_llm:
        report = review_file_no_llm(str(path))
    else:
        report = review_file(str(path))

    return report.to_markdown()


@mcp.tool()
def review_python_code(code: str, filename: str = "snippet.py", skip_llm: bool = False) -> str:
    """Review a Python code snippet for bugs, security issues, and code quality problems.

    Args:
        code: The Python source code to review.
        filename: Virtual filename for the code (used in report output).
        skip_llm: If True, skip the LLM review and only run static analysis.
    """
    if skip_llm:
        report = review_file_no_llm(filename, source=code)
    else:
        report = review_file(filename, source=code)

    return report.to_markdown()


@mcp.tool()
def review_python_diff(diff: str, file_path: str = "diff.py", skip_llm: bool = False) -> str:
    """Review only the changed lines from a git diff of a Python file.

    Args:
        diff: The unified diff text (output of git diff).
        file_path: Path to the file being diffed.
        skip_llm: If True, skip the LLM review.
    """
    added_lines = []
    for line in diff.splitlines():
        if line.startswith("+") and not line.startswith("+++"):
            added_lines.append(line[1:])

    if not added_lines:
        return "No added Python lines found in the diff."

    code = "\n".join(added_lines)
    if skip_llm:
        report = review_file_no_llm(file_path, source=code)
    else:
        report = review_file(file_path, source=code)

    return report.to_markdown()


@mcp.tool()
def get_code_metrics(file_path: str) -> str:
    """Get structural metrics for a Python file (complexity, function count, etc.) without running a full review.

    Args:
        file_path: Path to the Python file to analyze.
    """
    from .analyzers.ast_analyzer import analyze_file

    path = Path(file_path)
    if not path.exists():
        return f"Error: File not found: {file_path}"

    structure = analyze_file(str(path))
    lines = [
        f"# Code Metrics: `{file_path}`",
        "",
        f"- **Total lines:** {structure.total_lines}",
        f"- **Functions:** {len(structure.functions)}",
        f"- **Classes:** {len(structure.classes)}",
        f"- **Imports:** {len(structure.imports)}",
        f"- **Type annotations:** {'Yes' if structure.has_type_annotations else 'No'}",
        f"- **Docstrings:** {'Yes' if structure.has_docstrings else 'No'}",
        "",
    ]
    if structure.functions:
        lines.append("## Functions")
        lines.append("")
        lines.append("| Function | Lines | Complexity | Nesting | Async |")
        lines.append("|----------|-------|-----------|---------|-------|")
        for fn in structure.functions:
            lines.append(
                f"| `{fn.name}` | {fn.start_line}-{fn.end_line} | "
                f"{fn.complexity} | {fn.nested_depth} | "
                f"{'Yes' if fn.is_async else 'No'} |"
            )
        lines.append("")

    if structure.classes:
        lines.append("## Classes")
        lines.append("")
        for cls in structure.classes:
            lines.append(f"### `{cls.name}` (lines {cls.start_line}-{cls.end_line})")
            lines.append(f"- Bases: {', '.join(cls.bases) or 'none'}")
            lines.append(f"- Methods: {len(cls.methods)}")
            lines.append("")

    return "\n".join(lines)


def main():
    mcp.run()


if __name__ == "__main__":
    main()
