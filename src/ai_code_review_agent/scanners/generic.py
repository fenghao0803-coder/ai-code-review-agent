from __future__ import annotations

import re

from ai_code_review_agent.models import Category, Finding, ReviewContext, Severity
from ai_code_review_agent.scanners.base import Scanner


class GenericScanner(Scanner):
    JS_TS_DANGERS: tuple[tuple[str, re.Pattern[str], Severity, Category, str, str], ...] = (
        (
            "js-eval",
            re.compile(r"\beval\s*\("),
            Severity.CRITICAL,
            Category.SECURITY,
            "Dynamic eval used",
            "Avoid eval(); parse data with JSON.parse or use explicit dispatch logic.",
        ),
        (
            "js-function-constructor",
            re.compile(r"\bnew\s+Function\s*\("),
            Severity.HIGH,
            Category.SECURITY,
            "Function constructor executes dynamic code",
            "Replace dynamic code generation with explicit functions or a safe expression parser.",
        ),
        (
            "js-inner-html",
            re.compile(r"\.innerHTML\s*="),
            Severity.HIGH,
            Category.SECURITY,
            "Potential XSS via innerHTML",
            "Use textContent or a vetted sanitizer before writing HTML.",
        ),
        (
            "js-dangerously-set-inner-html",
            re.compile(r"dangerouslySetInnerHTML"),
            Severity.HIGH,
            Category.SECURITY,
            "React dangerouslySetInnerHTML used",
            "Avoid raw HTML. If unavoidable, sanitize with a trusted HTML sanitizer and add tests.",
        ),
        (
            "js-child-process-exec",
            re.compile(r"\bexec\s*\("),
            Severity.HIGH,
            Category.SECURITY,
            "child_process exec-like call found",
            "Prefer spawn/execFile with an argument array and strict input validation.",
        ),
        (
            "js-no-timeout-fetch",
            re.compile(r"\bfetch\s*\([^\n]+\)"),
            Severity.LOW,
            Category.RELIABILITY,
            "Fetch call should have cancellation/timeout strategy",
            "Use AbortController or a project HTTP client with default timeouts.",
        ),
    )

    GENERAL_PATTERNS: tuple[tuple[str, re.Pattern[str], Severity, Category, str, str], ...] = (
        (
            "sql-string-formatting",
            re.compile(r"(?i)(select|insert|update|delete).*(\+|f['\"]|\.format\(|`\$\{)"),
            Severity.HIGH,
            Category.SECURITY,
            "Possible SQL string interpolation",
            "Use parameterized queries or the ORM query builder instead of interpolating values.",
        ),
        (
            "todo-left-in-code",
            re.compile(r"\b(TODO|FIXME|XXX)\b"),
            Severity.INFO,
            Category.MAINTAINABILITY,
            "TODO/FIXME marker found",
            "Resolve it or link it to a tracked issue before merging generated code.",
        ),
    )

    def scan(self, context: ReviewContext) -> list[Finding]:
        findings: list[Finding] = []
        for file in context.changed_files:
            patterns = list(self.GENERAL_PATTERNS)
            if file.language in {"javascript", "typescript"}:
                patterns.extend(self.JS_TS_DANGERS)
            for line_no, line in enumerate(file.content.splitlines(), start=1):
                for rule_id, pattern, severity, category, title, suggestion in patterns:
                    match = pattern.search(line)
                    if not match:
                        continue
                    findings.append(
                        Finding(
                            rule_id=rule_id,
                            title=title,
                            message=title,
                            severity=severity,
                            category=category,
                            path=file.path,
                            line=line_no,
                            column=match.start() + 1,
                            evidence=line.strip()[:240],
                            suggestion=suggestion,
                        )
                    )
        return findings
