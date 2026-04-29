from __future__ import annotations

from pathlib import Path

from ai_code_review_agent.config import AgentConfig
from ai_code_review_agent.git_utils import build_context
from ai_code_review_agent.llm.openai_reviewer import LLMUnavailable, OpenAIReviewer
from ai_code_review_agent.models import Category, Finding, ReviewResult, Severity
from ai_code_review_agent.scanners import GenericScanner, PythonAstScanner, SecretScanner, StyleScanner
from ai_code_review_agent.test_generator import TestGenerator


class ReviewAgent:
    def __init__(self, config: AgentConfig) -> None:
        self.config = config
        self.scanners = [
            SecretScanner(config),
            PythonAstScanner(config),
            GenericScanner(config),
            StyleScanner(config),
        ]
        self.test_generator = TestGenerator()

    def review(
        self,
        repo_path: Path,
        base_ref: str | None = None,
        head_ref: str | None = None,
        mode: str = "diff",
        use_llm: bool = False,
        write_tests: bool = False,
        overwrite_tests: bool = False,
    ) -> ReviewResult:
        context = build_context(repo_path, self.config, base_ref=base_ref, head_ref=head_ref, mode=mode)
        findings: list[Finding] = []
        for scanner in self.scanners:
            findings.extend(scanner.scan(context))

        metadata: dict[str, object] = {
            "repo_path": str(context.repo_path),
            "mode": context.mode,
            "base_ref": context.base_ref,
            "head_ref": context.head_ref,
            "changed_files": [file.path for file in context.changed_files],
            "llm_enabled": use_llm,
        }

        if use_llm:
            try:
                findings.extend(OpenAIReviewer(self.config).review(context, findings))
            except LLMUnavailable as exc:
                findings.append(
                    Finding(
                        rule_id="llm-unavailable",
                        title="LLM review unavailable",
                        message=str(exc),
                        severity=Severity.INFO,
                        category=Category.LLM,
                        suggestion="Set OPENAI_API_KEY and install with the [llm] extra, or run with --no-llm.",
                        source="llm",
                    )
                )
            except Exception as exc:  # pragma: no cover - external API failure
                findings.append(
                    Finding(
                        rule_id="llm-review-failed",
                        title="LLM review failed",
                        message=f"{type(exc).__name__}: {exc}",
                        severity=Severity.INFO,
                        category=Category.LLM,
                        suggestion="Inspect credentials/network/model configuration or re-run without --llm.",
                        source="llm",
                    )
                )

        findings = self._deduplicate(findings)
        test_suggestions = self.test_generator.generate(context.changed_files, findings)
        if write_tests:
            written = self.test_generator.write(context.repo_path, test_suggestions, overwrite=overwrite_tests)
            metadata["tests_written"] = written

        worst = max((finding.severity for finding in findings), key=lambda sev: sev.score, default=Severity.INFO)
        ok = worst.score < self.config.fail_on_severity.score
        summary = self._summary(len(context.changed_files), findings, worst, ok)
        return ReviewResult(
            ok=ok,
            summary=summary,
            findings=findings,
            test_suggestions=test_suggestions,
            metadata=metadata,
        )

    @staticmethod
    def _deduplicate(findings: list[Finding]) -> list[Finding]:
        seen: set[tuple[object, ...]] = set()
        unique: list[Finding] = []
        for finding in findings:
            key = (
                finding.rule_id,
                finding.path,
                finding.line,
                finding.column,
                finding.message,
            )
            if key in seen:
                continue
            seen.add(key)
            unique.append(finding)
        return unique

    def _summary(self, file_count: int, findings: list[Finding], worst: Severity, ok: bool) -> str:
        status = "passed" if ok else "failed"
        return (
            f"AI code review {status}: scanned {file_count} file(s), "
            f"found {len(findings)} issue(s), worst severity={worst}, "
            f"fail threshold={self.config.fail_on_severity}."
        )
