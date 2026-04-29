from pathlib import Path

from ai_code_review_agent.config import AgentConfig
from ai_code_review_agent.models import FileSnapshot, ReviewContext, Severity
from ai_code_review_agent.scanners.secrets import SecretScanner


def test_secret_scanner_detects_openai_key() -> None:
    context = ReviewContext(
        repo_path=Path("."),
        mode="all",
        changed_files=[
            FileSnapshot(
                path="app.py",
                language="python",
                content='API_KEY = "sk-abc123abc123abc123abc123abc123"\n',
            )
        ],
    )
    findings = SecretScanner(AgentConfig()).scan(context)
    assert any(f.rule_id == "secret-openai-api-key" for f in findings)
    assert max((f.severity for f in findings), key=lambda s: s.score) == Severity.CRITICAL
    assert all("sk-abc" not in (f.evidence or "") for f in findings)
