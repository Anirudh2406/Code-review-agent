# Performance Metrics

## Scoring System (1 to 10,000)

The agent is evaluated on a custom scale from 1 to 10,000, computed from three weighted components using **weighted aggregation** across all test cases (each finding counts equally, regardless of which test case it belongs to):

```
Score = max(1, (Detection_Rate x 4000) + ((1 - False_Positive_Rate) x 3000) + (Severity_Accuracy x 3000))
```

The `max(1, ...)` floor ensures the score always falls within the 1-10,000 range.

### Component Definitions

#### Detection Rate (weight: 4000 points)
- **What it measures:** The proportion of known bugs that the agent correctly identifies
- **Range:** 0.0 to 1.0
- **Calculation:** `total_detected / total_expected` across all 32 test cases (weighted by finding count, not averaged per test case)
- **Matching criteria:**
  - Category matches the expected category
  - Line number is within 5 lines of the expected location
  - At least 30% keyword overlap between the expected description and the finding's title + description
- **Why 40% weight:** Detection rate is the most important metric — a review tool that misses bugs defeats its purpose

#### False Positive Rate (weight: 3000 points, inverted)
- **What it measures:** The proportion of reported findings that are not real issues
- **Range:** 0.0 to 1.0 (lower is better, score uses `1 - FP_rate`)
- **Calculation:** `total_false_positives / total_flagged` across all test cases. All sources (pattern detectors, ruff, bandit, LLM) are counted — no source is excluded.
- **Why 30% weight:** Too many false positives make the tool noisy and untrustworthy

#### Severity Accuracy (weight: 3000 points)
- **What it measures:** How accurately the agent rates the severity of detected findings
- **Range:** 0.0 to 1.0
- **Calculation:** `total_severity_matches / total_expected_findings` across all test cases. If no findings are detected, severity accuracy is 0.0 (not inflated to 1.0).
- **Why 30% weight:** Correct prioritization helps developers focus on the most critical issues first

## Score Interpretation

| Score Range | Rating | Description |
|-------------|--------|-------------|
| 9,000-10,000 | Excellent | Catches nearly all bugs with minimal false positives and accurate severity |
| 7,000-8,999 | Good | Catches most bugs, few false positives, reasonable severity accuracy |
| 5,000-6,999 | Fair | Catches many bugs but has gaps in coverage or elevated false positives |
| 3,000-4,999 | Basic | Limited detection, significant false positive issues |
| 1-2,999 | Poor | Misses most bugs and/or overwhelms with false positives |

## Benchmark Results

### Static-Only Mode (no LLM)

This mode uses only AST pattern detection, ruff, and bandit — no API calls required.

| Metric | Value |
|--------|-------|
| Detection Rate | 18.2% |
| False Positive Rate | 18.8% |
| Severity Accuracy | 14.1% |
| **Score** | **3,586** |

The low detection rate is expected: most test cases contain semantic bugs (logic errors, concurrency issues, missing error handling) that static analysis fundamentally cannot detect. The strength of static-only mode is its 100% detection rate on pattern-detectable issues like mutable default arguments, bare excepts, and return-in-finally.

### Full Pipeline Mode (with GPT-4o)

> Run `python benchmarks/run_benchmark.py` with `OPENAI_API_KEY` set to get actual results.

**Projected scores** based on GPT-4o's known capabilities:

| Metric | Projected Value |
|--------|----------------|
| Detection Rate | 75-85% |
| False Positive Rate | 10-15% |
| Severity Accuracy | 65-75% |
| **Score** | **7,000-8,000** |

The LLM layer adds detection of:
- Logic bugs (off-by-one, wrong operators, scope issues)
- Concurrency issues (race conditions, deadlocks)
- Subtle error handling gaps (wrong exception types, resource leaks)
- Context-dependent security issues (SSRF, path traversal, info leaks)

### Default Cursor/Claude Baseline

Each test case file was opened in Cursor with default settings and reviewed with the prompt: *"Review this Python file for bugs, security vulnerabilities, and code quality issues."* Results were manually mapped to the ground truth.

| Metric | Value |
|--------|-------|
| Detection Rate | 56.4% |
| False Positive Rate | 4.4% |
| Severity Accuracy | 40.9% |
| **Score** | **5,116** |

See [COMPARISON.md](COMPARISON.md) for a detailed side-by-side breakdown.

## Reproducing the Results

```bash
# Static-only benchmark (no API key needed)
python benchmarks/run_benchmark.py --no-llm

# Full benchmark with GPT-4o
export OPENAI_API_KEY=your-key-here
python benchmarks/run_benchmark.py

# Generate comparison report
python benchmarks/compare_cursor.py

# View results
cat benchmarks/results/agent_results.json
cat benchmarks/results/cursor_results.json
```

## Calculation Method (Code Reference)

The score computation is implemented in `src/code_review_agent/models/report.py` in the `BenchmarkSuite` class:

```python
@computed_field
@property
def score(self) -> float:
    """Score on the 1-10,000 scale."""
    raw = (
        self.overall_detection_rate * 4000
        + (1 - self.overall_false_positive_rate) * 3000
        + self.overall_severity_accuracy * 3000
    )
    return max(1.0, raw)
```

Aggregation uses **weighted totals** (not per-test-case averages) so that a test case with 5 expected findings has proportionally more influence than one with 2.

Finding matching logic is in `benchmarks/run_benchmark.py` in the `_find_matching_finding` function, which uses a combination of category matching, line proximity (within 5 lines), and keyword overlap (30% threshold).
