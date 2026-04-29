from ai_code_review_agent.models import Category, Finding, ReviewResult, Severity
from ai_code_review_agent.reporting import Reporter


def test_markdown_report_contains_findings() -> None:
    result = ReviewResult(
        ok=False,
        summary="failed",
        findings=[
            Finding(
                rule_id="x",
                title="Bad",
                message="Bad thing",
                severity=Severity.HIGH,
                category=Category.SECURITY,
                path="app.py",
                line=1,
            )
        ],
    )
    markdown = Reporter.to_markdown(result)
    assert "AI Code Review Report" in markdown
    assert "Bad thing" in markdown


def test_sarif_report_contains_rule() -> None:
    result = ReviewResult(
        ok=False,
        summary="failed",
        findings=[Finding(rule_id="x", title="Bad", message="Bad", severity=Severity.HIGH)],
    )
    sarif = Reporter.to_sarif(result)
    assert sarif["version"] == "2.1.0"
    assert sarif["runs"][0]["results"][0]["ruleId"] == "x"
