from pathlib import Path

from ai_code_review_agent.config import AgentConfig
from ai_code_review_agent.models import FileSnapshot, ReviewContext
from ai_code_review_agent.scanners.python_ast import PythonAstScanner


def scan(content: str):
    context = ReviewContext(
        repo_path=Path("."),
        mode="all",
        changed_files=[FileSnapshot(path="app.py", language="python", content=content)],
    )
    return PythonAstScanner(AgentConfig()).scan(context)


def test_detects_eval() -> None:
    findings = scan("def f(x):\n    return eval(x)\n")
    assert any(f.rule_id == "py-eval" for f in findings)


def test_detects_request_without_timeout() -> None:
    findings = scan("import requests\ndef f():\n    return requests.get('https://example.com')\n")
    assert any(f.rule_id == "py-requests-no-timeout" for f in findings)


def test_detects_syntax_error() -> None:
    findings = scan("def broken(:\n")
    assert any(f.rule_id == "python-syntax-error" for f in findings)
