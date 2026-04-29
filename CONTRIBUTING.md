# Contributing

1. Create a feature branch.
2. Install development dependencies with `pip install -e ".[dev,llm]"`.
3. Run `ruff check .`, `mypy src`, and `pytest`.
4. Add or update tests for new scanner rules.
5. Keep rules actionable and avoid noisy findings.

When adding a scanner rule, include:

- a stable `rule_id`
- severity rationale
- an actionable suggestion
- a regression test
