from __future__ import annotations

import re
from pathlib import Path

from ai_code_review_agent.models import Category, Finding, ReviewContext, Severity
from ai_code_review_agent.scanners.base import Scanner


class StyleScanner(Scanner):
    def scan(self, context: ReviewContext) -> list[Finding]:
        findings: list[Finding] = []
        findings.extend(self._scan_line_length(context))
        findings.extend(self._scan_forbidden_patterns(context))
        findings.extend(self._scan_test_coverage_convention(context))
        return findings

    def _scan_line_length(self, context: ReviewContext) -> list[Finding]:
        max_len = self.config.conventions.line_length
        findings: list[Finding] = []
        for file in context.changed_files:
            if file.language in {"markdown", "json"}:
                continue
            for line_no, line in enumerate(file.content.splitlines(), start=1):
                if len(line) > max_len:
                    findings.append(
                        Finding(
                            rule_id="style-line-length",
                            title="Line is longer than project convention",
                            message=f"Line length is {len(line)}; configured limit is {max_len}.",
                            severity=Severity.LOW,
                            category=Category.STYLE,
                            path=file.path,
                            line=line_no,
                            column=max_len + 1,
                            suggestion="Wrap the line or extract intermediate variables for readability.",
                        )
                    )
        return findings

    def _scan_forbidden_patterns(self, context: ReviewContext) -> list[Finding]:
        findings: list[Finding] = []
        compiled = [
            (pattern_cfg, re.compile(pattern_cfg.pattern))
            for pattern_cfg in self.config.conventions.forbidden_patterns
        ]
        for file in context.changed_files:
            for line_no, line in enumerate(file.content.splitlines(), start=1):
                for pattern_cfg, pattern in compiled:
                    match = pattern.search(line)
                    if not match:
                        continue
                    findings.append(
                        Finding(
                            rule_id=f"convention-{pattern_cfg.id}",
                            title="Project convention violation",
                            message=pattern_cfg.message,
                            severity=pattern_cfg.severity,
                            category=Category.STYLE,
                            path=file.path,
                            line=line_no,
                            column=match.start() + 1,
                            evidence=line.strip()[:240],
                            suggestion="Adjust the code to match the rule in code_review_agent.yaml.",
                        )
                    )
        return findings

    def _scan_test_coverage_convention(self, context: ReviewContext) -> list[Finding]:
        if not self.config.conventions.require_tests_for_changed_code:
            return []
        changed_paths = {file.path for file in context.changed_files}
        all_repo_files = set()
        try:
            all_repo_files = {
                path.relative_to(context.repo_path).as_posix()
                for path in context.repo_path.rglob("*")
                if path.is_file()
            }
        except OSError:
            all_repo_files = changed_paths

        findings: list[Finding] = []
        for file in context.changed_files:
            if self._is_test_file(file.path):
                continue
            if file.language not in {"python", "javascript", "typescript"}:
                continue
            if not self._has_matching_test(file.path, file.language, changed_paths | all_repo_files):
                findings.append(
                    Finding(
                        rule_id="tests-missing-for-changed-code",
                        title="Changed code has no matching test file",
                        message="Generated code changed application logic but no nearby test file was found.",
                        severity=Severity.MEDIUM,
                        category=Category.TESTING,
                        path=file.path,
                        suggestion="Add unit tests for success, failure, edge cases, and security-sensitive behavior.",
                    )
                )
        return findings

    @staticmethod
    def _is_test_file(path: str) -> bool:
        p = Path(path)
        name = p.name.lower()
        return (
            name.startswith("test_")
            or name.endswith("_test.py")
            or ".test." in name
            or ".spec." in name
            or "tests" in p.parts
        )

    def _has_matching_test(self, path: str, language: str, candidates: set[str]) -> bool:
        stem = Path(path).stem
        patterns = self.config.conventions.test_file_patterns.get(language, [])
        if language == "python":
            patterns = patterns or ["tests/test_{stem}.py", "test_{stem}.py"]
        elif language == "javascript":
            patterns = patterns or ["{stem}.test.js", "{stem}.spec.js", "tests/{stem}.test.js"]
        elif language == "typescript":
            patterns = patterns or ["{stem}.test.ts", "{stem}.spec.ts", "tests/{stem}.test.ts"]
        expected = {pattern.format(stem=stem) for pattern in patterns}
        return any(candidate.endswith(tuple(expected)) or candidate in expected for candidate in candidates)
