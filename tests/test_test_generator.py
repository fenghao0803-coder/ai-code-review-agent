from ai_code_review_agent.models import Category, FileSnapshot, Finding, Severity
from ai_code_review_agent.test_generator import TestGenerator


def test_generates_pytest_suggestion() -> None:
    files = [FileSnapshot(path="src/math_utils.py", language="python", content="def add(a, b):\n    return a + b\n")]
    findings = [
        Finding(
            rule_id="tests-missing-for-changed-code",
            title="Missing tests",
            message="Missing tests",
            severity=Severity.MEDIUM,
            category=Category.TESTING,
            path="src/math_utils.py",
        )
    ]
    suggestions = TestGenerator().generate(files, findings)
    assert suggestions
    assert suggestions[0].path == "tests/test_math_utils.py"
    assert "test_add_happy_path" in suggestions[0].content
