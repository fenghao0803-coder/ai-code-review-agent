from __future__ import annotations

import math
import re
from collections.abc import Iterable

from ai_code_review_agent.models import Category, Finding, ReviewContext, Severity
from ai_code_review_agent.scanners.base import Scanner


class SecretScanner(Scanner):
    """Regex + entropy based secret scanner.

    It intentionally reports likely secrets without printing full values.
    """

    SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str], Severity, str], ...] = (
        (
            "secret-openai-api-key",
            re.compile(r"\bsk-[A-Za-z0-9_\-]{20,}\b"),
            Severity.CRITICAL,
            "OpenAI API key appears to be hard-coded.",
        ),
        (
            "secret-github-token",
            re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{20,}\b"),
            Severity.CRITICAL,
            "GitHub token appears to be hard-coded.",
        ),
        (
            "secret-aws-access-key",
            re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
            Severity.CRITICAL,
            "AWS access key appears to be hard-coded.",
        ),
        (
            "secret-private-key",
            re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----"),
            Severity.CRITICAL,
            "Private key material appears in source code.",
        ),
        (
            "secret-jwt",
            re.compile(r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"),
            Severity.HIGH,
            "JWT-like token appears to be hard-coded.",
        ),
        (
            "secret-generic-assignment",
            re.compile(
                r"(?i)\b(api[_-]?key|secret|token|password|passwd|pwd)\b\s*[:=]\s*['\"]([^'\"]{12,})['\"]"
            ),
            Severity.HIGH,
            "Credential-like value appears to be hard-coded.",
        ),
    )

    def scan(self, context: ReviewContext) -> list[Finding]:
        findings: list[Finding] = []
        for file in context.changed_files:
            if file.language in {"markdown"}:
                continue
            for line_no, line in enumerate(file.content.splitlines(), start=1):
                if self._is_allowlisted_line(line):
                    continue
                findings.extend(self._scan_line(file.path, line_no, line))
        return findings

    def _scan_line(self, path: str, line_no: int, line: str) -> Iterable[Finding]:
        for rule_id, pattern, severity, message in self.SECRET_PATTERNS:
            match = pattern.search(line)
            if not match:
                continue
            yield Finding(
                rule_id=rule_id,
                title="Potential secret committed",
                message=message,
                severity=severity,
                category=Category.SECURITY,
                path=path,
                line=line_no,
                column=match.start() + 1,
                evidence=self._redact(line.strip()),
                suggestion="Move the secret to a secret manager or environment variable, rotate it, and remove it from git history if already pushed.",
            )

        for token in re.findall(r"[A-Za-z0-9_+/=-]{32,}", line):
            if self._looks_like_hash(token):
                continue
            if self._entropy(token) >= 4.2:
                yield Finding(
                    rule_id="secret-high-entropy-string",
                    title="High-entropy string",
                    message="High-entropy token found; it may be a credential or session secret.",
                    severity=Severity.MEDIUM,
                    category=Category.SECURITY,
                    path=path,
                    line=line_no,
                    column=max(line.find(token), 0) + 1,
                    evidence=self._redact(line.strip()),
                    suggestion="Confirm this is not a credential. If it is needed at runtime, load it from environment or a secret store.",
                )

    @staticmethod
    def _entropy(value: str) -> float:
        if not value:
            return 0.0
        frequencies = {char: value.count(char) / len(value) for char in set(value)}
        return -sum(probability * math.log2(probability) for probability in frequencies.values())

    @staticmethod
    def _looks_like_hash(value: str) -> bool:
        return bool(re.fullmatch(r"[a-fA-F0-9]{32}|[a-fA-F0-9]{40}|[a-fA-F0-9]{64}", value))

    @staticmethod
    def _redact(line: str) -> str:
        return re.sub(r"(['\"]?)[A-Za-z0-9_+/=-]{16,}\1", "<redacted>", line)

    @staticmethod
    def _is_allowlisted_line(line: str) -> bool:
        lowered = line.lower()
        return "pragma: allowlist secret" in lowered or "nosec" in lowered
