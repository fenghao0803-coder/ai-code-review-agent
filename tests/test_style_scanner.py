from pathlib import Path

from ai_code_review_agent.config import AgentConfig, ConventionConfig, ForbiddenPattern
from ai_code_review_agent.models import FileSnapshot, ReviewContext, Severity
from ai_code_review_agent.scanners.style import StyleScanner


def test_forbidden_pattern_detected() -> None:
    config = AgentConfig(
        conventions=ConventionConfig(
            forbidden_patterns=[
                ForbiddenPattern(
                    id="debug-print",
                    pattern=r"print\(",
                    severity=Severity.LOW,
                    message="No print statements.",
                )
            ],
            require_tests_for_changed_code=False,
        )
    )
    context = ReviewContext(
        repo_path=Path("."),
        mode="all",
        changed_files=[FileSnapshot(path="app.py", language="python", content="print('debug')\n")],
    )
    findings = StyleScanner(config).scan(context)
    assert any(f.rule_id == "convention-debug-print" for f in findings)


def test_missing_tests_detected(tmp_path: Path) -> None:
    source = tmp_path / "src" / "app.py"
    source.parent.mkdir(parents=True)
    source.write_text("def add(a, b): return a + b\n", encoding="utf-8")
    context = ReviewContext(
        repo_path=tmp_path,
        mode="all",
        changed_files=[FileSnapshot(path="src/app.py", language="python", content=source.read_text())],
    )
    findings = StyleScanner(AgentConfig()).scan(context)
    assert any(f.rule_id == "tests-missing-for-changed-code" for f in findings)
