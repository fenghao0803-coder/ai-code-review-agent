# AI Code Review Agent

A local-first **Code Review Agent** for checking whether AI-generated code is:

- usable and likely to run in production workflows
- safe against common secret leaks and injection patterns
- aligned with project conventions
- backed by tests or starter test suggestions
- ready for CI gates and GitHub pull requests

The tool works without an LLM by default using deterministic scanners. You can optionally enable an OpenAI-backed reviewer for deeper reasoning about edge cases, design risks, and missing tests.

## Features

- **Static security checks**: hard-coded secrets, unsafe Python deserialization, `eval`/`exec`, shell command injection, disabled TLS verification, weak hashes, risky JS/TS DOM APIs.
- **Reliability checks**: syntax errors, missing HTTP timeouts, broad exception handling, non-interactive workflow issues.
- **Project rules**: YAML-configured include/exclude globs, line-length policy, forbidden patterns, test-file conventions, fail threshold.
- **Test assistant**: detects changed code without matching tests and can generate starter pytest/Vitest files.
- **LLM review**: optional OpenAI Responses API reviewer that returns structured findings.
- **CI output**: human, JSON, Markdown, and SARIF reports.
- **GitHub Actions**: ready-to-use workflow.

## Repository layout

```text
ai-code-review-agent/
├── .github/workflows/code-review-agent.yml
├── code_review_agent.yaml
├── pyproject.toml
├── README.md
├── src/ai_code_review_agent/
│   ├── agent.py
│   ├── cli.py
│   ├── config.py
│   ├── git_utils.py
│   ├── language.py
│   ├── models.py
│   ├── reporting.py
│   ├── test_generator.py
│   ├── llm/openai_reviewer.py
│   └── scanners/
└── tests/
```

## Quick start

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev,llm]"

# Scan changed files compared with HEAD; if not a git repo, scans matching files.
aicr review --repo .

# Scan every matching source file.
aicr review --repo . --all

# Create a Markdown report.
aicr review --repo . --all --format markdown --output reports/code-review.md

# Generate starter test files for changed code that has no matching tests.
aicr review --repo . --write-tests
```

## Optional LLM mode

```bash
export OPENAI_API_KEY="sk-..."
export AICR_MODEL="gpt-5.5-mini"
aicr review --repo . --base origin/main --head HEAD --llm
```

LLM mode is optional. Without `--llm`, no code is sent to an external provider.

## Configuration

Copy `code_review_agent.yaml` into the root of the repository you want to review and tune it:

```yaml
project_name: "my-project"
fail_on_severity: "high"
include_globs:
  - "**/*.py"
  - "**/*.ts"
exclude_globs:
  - ".git/**"
  - "node_modules/**"
conventions:
  line_length: 120
  require_tests_for_changed_code: true
  forbidden_patterns:
    - id: "debug-print"
      pattern: "console\\.log\\(|print\\("
      severity: "low"
      message: "Debug output found. Remove it or replace with project logger."
```

Severity order is: `info < low < medium < high < critical`. The process exits non-zero when the worst finding is greater than or equal to `fail_on_severity`.

## GitHub Actions

This project includes `.github/workflows/code-review-agent.yml`. For your own repository, copy the workflow and either:

1. install this package from a private/public package source, or
2. vendor this repository and run `pip install -e .[llm]`.

For LLM mode in CI, create a GitHub Actions secret named `OPENAI_API_KEY`.

## Examples

Run only deterministic checks in CI:

```bash
aicr review --repo . --base origin/main --head HEAD --format sarif --output reports/aicr.sarif
```

Run with LLM review and generate a human-readable report:

```bash
aicr review --repo . --base origin/main --head HEAD --llm --format markdown --output reports/aicr.md
```

## Development

```bash
pip install -e ".[dev,llm]"
ruff check .
mypy src
pytest
python -m build
```

## Notes and limitations

- This is a reviewer, not a formal verifier. Treat findings as review input, not a guarantee that code is safe.
- LLM suggestions can be wrong. Keep deterministic checks, tests, and human review in the merge path.
- Secret detections may include false positives; use `# nosec` or `# pragma: allowlist secret` only when you have verified the value is safe.

## License

MIT
