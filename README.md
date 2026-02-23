# Code Review Agent

An AI-powered Python code review agent that combines AST analysis, static analysis (ruff + bandit), and GPT-4o deep review into a single LangGraph pipeline. Built for Cursor integration via MCP server.

## Architecture

```
                    +------------------+
                    | Python File /    |
                    | Code Input       |
                    +--------+---------+
                             |
                    +--------v---------+
                    |  AST Parser Node |  Extracts structure, complexity,
                    |                  |  variable scoping, type annotations
                    +--------+---------+
                             |
                    +--------v---------+
                    | Static Analysis  |  Runs ruff (linting) and
                    | Node             |  bandit (security) analysis
                    +--------+---------+
                             |
                    +--------v---------+
                    | LLM Deep Review  |  GPT-4o reviews for logic bugs,
                    | Node             |  concurrency, error handling
                    +--------+---------+
                             |
                    +--------v---------+
                    |  Synthesizer     |  Deduplicates, assigns severity,
                    |  Node            |  generates structured report
                    +--------+---------+
                             |
                    +--------v---------+
                    | Review Report    |  Markdown, JSON, or table output
                    +------------------+
```

The pipeline is orchestrated by [LangGraph](https://github.com/langchain-ai/langgraph), providing a stateful, composable graph of review stages.

## Problem Specialization

**Problem:** Automated Python code review that catches bugs, security vulnerabilities, and code quality issues that static analysis alone misses.

**Why this problem:** Static tools like ruff, bandit, and pylint catch surface-level issues but miss logic bugs, race conditions, incorrect algorithm implementations, and subtle security flaws. LLMs can reason about code semantics but lack structured methodology. This agent combines both approaches:

- **Pattern detectors** catch Python-specific bugs (mutable defaults, bare excepts, scope issues) with 100% confidence and zero latency
- **Static analysis** (ruff + bandit) provides comprehensive linting and security scanning
- **LLM review** reasons about semantic correctness, concurrency safety, and edge cases
- **Synthesizer** deduplicates findings across all three layers and assigns unified severity

## Setup

### Prerequisites

- Python 3.11+
- An OpenAI API key (for the LLM review stage; optional for static-only mode)

### Installation

```bash
# Unzip and enter the project directory
cd code-review-agent

# Create virtual environment and install
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
pip install -e ".[dev]"

# Set up environment variables
cp .env.example .env
# Edit .env and add your OPENAI_API_KEY
```

### Cursor Integration (MCP Server)

The agent integrates with Cursor as an MCP server. The configuration is already in `.cursor/mcp.json`:

```json
{
  "mcpServers": {
    "code-review-agent": {
      "command": "uv",
      "args": ["run", "--directory", ".", "code-review-mcp"],
      "env": {
        "OPENAI_API_KEY": "${OPENAI_API_KEY}"
      }
    }
  }
}
```

Once configured, Cursor's AI can use the following tools:
- `review_python_file` — Review a Python file for bugs and security issues
- `review_python_code` — Review a code snippet
- `review_python_diff` — Review changed lines from a git diff
- `get_code_metrics` — Get structural metrics (complexity, function count, etc.)

## Usage

### CLI

```bash
# Review a single file (with LLM)
code-review file path/to/file.py

# Review a single file (static analysis only, no API key needed)
code-review file path/to/file.py --no-llm

# Review a directory
code-review dir src/ --no-llm

# Output as markdown
code-review file path/to/file.py -o markdown

# Output as JSON
code-review file path/to/file.py -o json
```

### Example Output

```
┌──────────────────────────────────────────────────────────────────────┐
│                     Review: example.py                               │
├──────────┬──────┬──────────────────┬──────────────────┬──────────────┤
│ Sev      │ Line │ Category         │ Title            │ Source       │
├──────────┼──────┼──────────────────┼──────────────────┼──────────────┤
│ CRITICAL │   12 │ security         │ Hardcoded secret │ pattern_det  │
│ HIGH     │    3 │ logic_bug        │ Mutable default  │ pattern_det  │
│ HIGH     │   18 │ error_handling   │ Bare except      │ pattern_det  │
│ MEDIUM   │    7 │ code_quality     │ High complexity  │ ast_analysis │
│ LOW      │   22 │ best_practice    │ == None          │ pattern_det  │
└──────────┴──────┴──────────────────┴──────────────────┴──────────────┘

Summary: 5 findings | Risk score: 17.5 | Duration: 3200ms
```

### Python API

```python
from code_review_agent.agent.graph import review_file, review_file_no_llm

# Full review (requires OPENAI_API_KEY)
report = review_file("path/to/file.py")

# Static-only review (no API key needed)
report = review_file_no_llm("path/to/file.py")

# Access findings
for finding in report.findings:
    print(f"[{finding.severity.value}] {finding.title} (line {finding.location.start_line})")

# Generate markdown report
print(report.to_markdown())
```

## What the Agent Detects

### Pattern Detectors (100% confidence, zero latency)
- Mutable default arguments
- Bare `except` clauses
- Empty except blocks (`except: pass`)
- `return` inside `finally`
- `eval()` / `exec()` usage
- Hardcoded secrets/passwords
- Shadowed Python builtins
- Comparison to `None` with `==`/`!=`
- Unreachable code after `return`/`raise`
- Unused variables

### Static Analysis (ruff + bandit)
- 800+ linting rules from ruff
- Security vulnerability detection from bandit
- Import ordering, naming conventions, type annotation checks

### LLM Deep Review (GPT-4o)
- Logic bugs: off-by-one errors, wrong operators, edge case failures
- Concurrency issues: race conditions, deadlocks, thread-unsafe patterns
- Error handling gaps: wrong exception types, resource leaks
- Security: path traversal, SSRF, information leakage
- Performance: algorithmic inefficiency, unnecessary allocations
- Type safety: `None` propagation, unsafe type coercion

## Performance Metrics

The agent is scored on a 1-10,000 scale using weighted aggregation across all 32 benchmark test cases (110 total expected findings):

```
Score = max(1, (Detection_Rate x 4000) + ((1 - False_Positive_Rate) x 3000) + (Severity_Accuracy x 3000))
```

- **Detection Rate** (40% weight): proportion of known bugs correctly identified
- **False Positive Rate** (30% weight, inverted): proportion of reported findings that are noise
- **Severity Accuracy** (30% weight): how often the agent assigns the correct severity level

| Mode | Detection Rate | False Positive Rate | Severity Accuracy | Score |
|------|---------------|--------------------|--------------------|-------|
| Static-only (measured) | 18.2% | 18.8% | 14.1% | 3,586 |
| With GPT-4o (projected) | 75-85% | 10-15% | 65-75% | 7,000-8,000 |

> **Note:** "With GPT-4o" scores are projections. Run the full benchmark with an API key to obtain actual numbers.

Run the benchmark yourself:

```bash
# Static-only (no API key needed)
python benchmarks/run_benchmark.py --no-llm

# Full benchmark
export OPENAI_API_KEY=your-key
python benchmarks/run_benchmark.py
```

See [docs/METRICS.md](docs/METRICS.md) for the full scoring methodology and [docs/COMPARISON.md](docs/COMPARISON.md) for comparison with default Cursor/Claude.

## Project Structure

```
code-review-agent/
├── .cursorrules                    # Cursor agent configuration
├── .cursor/mcp.json               # MCP server config for Cursor
├── .env.example                   # Environment variable template
├── pyproject.toml                 # Project config and dependencies
├── src/code_review_agent/
│   ├── cli.py                     # CLI entry point (typer)
│   ├── mcp_server.py              # MCP server for Cursor
│   ├── agent/
│   │   ├── graph.py               # LangGraph pipeline definition
│   │   ├── state.py               # Pipeline state schema
│   │   └── nodes/
│   │       ├── parser.py          # AST analysis node
│   │       ├── static.py          # ruff + bandit node
│   │       ├── llm_review.py      # GPT-4o deep review node
│   │       └── synthesizer.py     # Finding deduplication + report
│   ├── analyzers/
│   │   ├── ast_analyzer.py        # AST inspection utilities
│   │   ├── complexity.py          # Cyclomatic/cognitive complexity
│   │   └── patterns.py            # Python bug pattern detectors
│   ├── models/
│   │   ├── findings.py            # Pydantic models for findings
│   │   └── report.py              # Report generation + benchmarks
│   ├── schemas/
│   │   ├── agent_outputs.py       # Structured output schemas for all stages
│   │   └── validation.py          # validate_with_retry (retry-once validation)
│   └── refinement/
│       └── auto_refine.py         # Autonomous refinement loop
├── benchmarks/
│   ├── test_cases/                # 32 Python files with known bugs
│   │   ├── logic_bugs/            # 8 files: off-by-one, scope, mutation...
│   │   ├── security_issues/       # 8 files: injection, secrets, SSRF...
│   │   ├── error_handling/        # 8 files: bare except, resource leaks...
│   │   └── concurrency/           # 8 files: race conditions, deadlocks...
│   ├── ground_truth.json          # Expected findings for all test cases
│   ├── run_benchmark.py           # Single-agent benchmark runner
│   ├── run_benchmarks.py          # Side-by-side agent vs baseline comparison
│   ├── compare_cursor.py          # Comparison report generator
│   └── outputs/                   # Generated raw review outputs per case
├── tests/                         # Unit tests
└── docs/
    ├── METRICS.md                 # Scoring methodology
    └── COMPARISON.md              # Agent vs Cursor/Claude comparison
```

## Structured Output Enforcement

Every agent stage in the refinement pipeline returns a **schema-validated Pydantic model**, never a raw dict or unstructured text. If validation fails, the output is retried once before raising an error.

### Stage → Schema Mapping

| Stage | Function | Returns | Schema |
|-------|----------|---------|--------|
| Decomposer | `decompose()` | Relevant dimensions + detected patterns | `RequirementExtraction` |
| Evaluator | `evaluate()` | Per-dimension scores + overall score | `EvaluationResult` |
| Planner | `plan()` | Weak dimensions + strategy | `ImplementationPlan` |
| Coder | `_focused_llm_review()` | New findings for a dimension | `GeneratedCode` |

### Schema Definitions

All schemas live in `src/code_review_agent/schemas/agent_outputs.py`:

```python
from code_review_agent.schemas import (
    RequirementExtraction,  # decompose output
    EvaluationResult,       # evaluate output (contains DimensionScore per dim)
    ImplementationPlan,     # plan output
    GeneratedCode,          # coder output (wraps list[Finding])
)
```

### Validation Layer

The `validate_with_retry` utility (`schemas/validation.py`) enforces:

1. **First attempt** — validate data against the Pydantic model.
2. **On failure** — log a warning and retry validation once.
3. **On second failure** — log an error and raise `ValidationError`.

```python
from code_review_agent.schemas import validate_with_retry, RequirementExtraction

result = validate_with_retry(
    RequirementExtraction,
    {"relevant_dimensions": ["logic", "security"], "source_patterns": {}},
    context="decompose",
)
```

For LLM-based stages (coder), the entire LLM call is retried if the response fails to parse into valid findings.

## Design Decisions

1. **LangGraph over raw chains:** LangGraph provides a clear, composable graph structure where each node has a single responsibility. This makes it easy to add new analysis stages (e.g., a type-checking node) without modifying existing ones.

2. **Triple-layer analysis:** Static tools + pattern detectors + LLM gives redundant coverage. If the LLM has a bad day, the deterministic layers still catch their categories at 100%. The synthesizer deduplicates so the user doesn't see redundant findings.

3. **MCP server for Cursor:** Rather than just a CLI tool, the MCP server integrates directly into Cursor's AI workflow. Cursor's agent can autonomously decide to review code during development.

4. **Pydantic models throughout:** Every data structure is a Pydantic model with validation, serialization, and computed fields. This makes the codebase type-safe and the output machine-readable.

5. **Static-only mode:** The `--no-llm` flag allows using the agent without an API key. This is useful for CI/CD pipelines where LLM costs aren't justified, or for quick local checks.

## Autonomous Refinement Loop

The agent supports an iterative self-improvement mode: if the initial review scores below a quality threshold, it automatically identifies weak review dimensions, re-runs focused LLM analysis on only those dimensions, and repeats until the target quality is met or a maximum iteration count is reached.

### How It Works

```
┌─────────────┐     ┌──────────────┐     ┌─────────────┐
│  Decomposer │────>│  Full Review  │────>│  Evaluator  │
│  (AST scan) │     │  (pipeline)  │     │  (per-dim)  │
└─────────────┘     └──────────────┘     └──────┬──────┘
                                                │
                              Score >= threshold? ──Yes──> Done
                                                │
                                               No
                                                │
                                         ┌──────v──────┐
                                         │   Planner   │
                                         │ (weak dims) │
                                         └──────┬──────┘
                                                │
                                         ┌──────v──────┐
                                         │  Focused    │
                                         │  LLM Review │──── merge ──> loop back
                                         └─────────────┘              to Evaluator
```

**Stages:**

1. **Decomposer** — Analyzes source code via AST to determine which review dimensions are relevant (security, concurrency, error handling, logic, performance, type safety). Only dimensions with matching code patterns are activated.

2. **Coder** — Runs the full review pipeline (AST parser + static analysis + LLM + synthesizer) on the initial pass.

3. **Evaluator** — Scores the review across each relevant dimension on a 0-100 scale based on finding count, confidence, and suggestion quality. Dimensions scoring below `threshold / 100` are flagged as weak. The overall score maps to the 1-10,000 scale.

4. **Planner** — Selects weak dimensions and prepares dimension-specific prompts (e.g., "Focus EXCLUSIVELY on concurrency...") that are more targeted than the generic review prompt.

5. **Focused Re-review** — Calls the LLM with each focused prompt, parses new findings, deduplicates against existing findings, and merges into the report. The loop then re-evaluates.

### CLI Usage

```bash
# Basic refinement (default: threshold=8500, max 3 iterations)
code-review file path/to/file.py --auto-refine

# Custom threshold and iteration limit
code-review file path/to/file.py --auto-refine --refine-threshold 9000 --refine-max-iter 5

# Static-only mode (refinement is limited since no LLM)
code-review file path/to/file.py --auto-refine --no-llm
```

### Python API

```python
from code_review_agent.refinement import refine_until_threshold

result = refine_until_threshold(
    "path/to/file.py",
    threshold=8500,
    max_iter=3,
    use_llm=True,
)

print(f"Converged: {result['converged']}")
print(f"Final score: {result['final_score']}/10,000")
print(f"Iterations: {len(result['iterations'])}")

for it in result["iterations"]:
    print(f"  #{it['iteration']}: score={it['overall_score']:.0f}, "
          f"weak={it['weak_dimensions']}, added={it['findings_added']}")

# The final report with all findings
report = result["report"]
print(report.to_markdown())
```

### Design Rationale

- **Dimension-aware**: Instead of re-running the entire review, the loop only targets categories where coverage is weak, reducing redundant LLM calls and cost.
- **Deterministic scoring**: The evaluation formula is purely arithmetic (finding count, confidence, suggestion presence) with no randomness, ensuring the same findings always produce the same score.
- **Graceful degradation**: In static-only mode (`--no-llm`), the loop evaluates once and returns — no wasted iterations since deterministic analysis can't improve on re-run.
- **Bounded cost**: `max_iter` caps the number of additional LLM calls. With 6 possible dimensions and 3 iterations, the worst case is 18 additional API calls, but typically only 2-4 dimensions are relevant per file.

## Reproducible Benchmarking

The project includes a deterministic benchmark runner that performs a side-by-side comparison of the agent pipeline against a baseline (simulated default Cursor/Claude review). Both are scored against the same ground truth using the same scoring engine.

### Scoring Dimensions

| Dimension   | Weight | Meaning |
|-------------|--------|---------|
| Coverage    | 25%    | Fraction of expected findings detected |
| Correctness | 20%    | Precision — true positives / all reported findings |
| Structure   | 15%    | Quality of finding metadata (description, suggestion, line number) |
| Security    | 20%    | Detection rate on security-category findings |
| Edge Cases  | 20%    | Detection rate on logic/concurrency findings |
| **Final**   | —      | Weighted composite on a 1–10,000 scale |

Weights redistribute automatically when a dimension has no applicable expected findings for a given test case.

### Running the Benchmark

```bash
# Static-only (no API key needed; baseline uses stored Cursor/Claude results)
python benchmarks/run_benchmarks.py --no-llm

# Full benchmark with LLM (agent uses pipeline, baseline uses generic GPT-4o prompt)
export OPENAI_API_KEY=your-key
python benchmarks/run_benchmarks.py

# Custom output path
python benchmarks/run_benchmarks.py --output my_results.json
```

### What Happens

1. **10 curated cases** are selected across all four categories (security, logic bugs, error handling, concurrency).
2. For each case the agent pipeline runs, then the baseline runs.
3. Both outputs are matched against the same ground truth using category + line proximity + keyword overlap.
4. Five dimension scores are computed per case, then aggregated across all cases.
5. A formatted comparison table is printed, and structured JSON results are saved to `benchmarks/results.json`.
6. Raw review outputs for each case are stored in `benchmarks/outputs/`.

### Determinism Guarantees

- **Scoring engine:** Purely arithmetic — no randomness, no sampling, no shuffling.
- **LLM calls:** `temperature=0` and `seed=42` for the baseline; agent pipeline uses `temperature=0`.
- **Matching logic:** Deterministic keyword overlap + line proximity thresholds.
- **Stored baseline:** When `--no-llm` is used, the baseline comes from `benchmarks/results/cursor_results.json`, which is fixed data.

### Example Output

```
BENCHMARK COMPARISON — Agent vs Baseline
================================================================
Case                         Covg    Corr    Stru    Secu    Edge   Score
----------------------------------------------------------------
A: sql_command_injection     33.3%  100.0%   55.6%   33.3%      —   3583
B: sql_command_injection     66.7%  100.0%   33.3%   66.7%      —   5375
...
OVERALL                      Covg    Corr    Stru    Secu    Edge   Score
----------------------------------------------------------------
                    AGENT    20.0%   81.2%   53.8%   25.0%   14.3%  3574
                 BASELINE    50.0%   97.1%   40.0%   50.0%   28.6%  5246
```

## Security

- All API keys are loaded from environment variables (`OPENAI_API_KEY`)
- `.env.example` contains only placeholder values
- `.gitignore` excludes `.env` and all secret files
- No credentials are hardcoded anywhere in the codebase
- The agent itself detects hardcoded secrets in reviewed code

## Limitations

- **Python only.** The agent analyzes Python source files exclusively. Other languages are not supported.
- **Single-file scope.** Each review analyzes one file in isolation — cross-file data flow, import chains, and project-wide invariants are not tracked.
- **No type-checking integration.** The agent does not run mypy or pyright; type-related findings come from heuristic AST patterns and LLM reasoning.
- **LLM cost and latency.** Full-pipeline reviews (with GPT-4o) incur API costs (~$0.01-0.03 per file) and add 3-8 seconds of latency per file.
- **LLM non-determinism.** Even with `temperature=0`, LLM responses can vary across model versions and API updates, affecting reproducibility of full-pipeline benchmarks.
- **Diff review context loss.** `review_python_diff` extracts only added lines, losing surrounding context that may be needed to understand the full picture.

## Future Improvements

- **Multi-language support** — Extend pattern detectors and AST analysis to JavaScript/TypeScript and Go.
- **Cross-file analysis** — Track imports and call graphs to detect issues that span module boundaries.
- **Pre-commit hook** — Ship a pre-commit configuration so the agent runs automatically before each commit.
- **Caching layer** — Cache LLM review results by content hash to avoid redundant API calls on unchanged code.
- **Type-checker integration** — Run mypy or pyright as an additional analysis node in the LangGraph pipeline.
- **Custom rule definitions** — Allow users to define project-specific patterns (e.g., "never use `datetime.now()` without timezone") via a YAML config.
- **Confidence calibration** — Use benchmark results to calibrate confidence scores so they reflect true precision.

## License

MIT — see [LICENSE](LICENSE) for details.
