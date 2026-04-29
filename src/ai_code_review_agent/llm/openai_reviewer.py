from __future__ import annotations

import json
import os
from typing import Any

from ai_code_review_agent.config import AgentConfig
from ai_code_review_agent.models import Category, Finding, ReviewContext, Severity


class LLMUnavailable(RuntimeError):
    pass


class OpenAIReviewer:
    """Optional LLM reviewer.

    Static scanners are local and deterministic. This reviewer adds higher-level reasoning
    about intent, missing edge cases, and project fit when OPENAI_API_KEY is present.
    """

    def __init__(self, config: AgentConfig, model: str | None = None) -> None:
        self.config = config
        self.model = model or os.getenv("AICR_MODEL") or config.llm.model

    def review(self, context: ReviewContext, static_findings: list[Finding]) -> list[Finding]:
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise LLMUnavailable("OPENAI_API_KEY is not set")
        try:
            from openai import OpenAI
        except ImportError as exc:  # pragma: no cover - environment dependent
            raise LLMUnavailable("Install the LLM extra: pip install 'ai-code-review-agent[llm]'") from exc

        client = OpenAI(api_key=api_key)
        prompt = self._build_prompt(context, static_findings)
        response = client.responses.create(
            model=self.model,
            input=[
                {
                    "role": "system",
                    "content": (
                        "You are a senior code reviewer focused on AI-generated code. "
                        "Return strict JSON only. Do not include markdown."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            temperature=self.config.llm.temperature,
        )
        text = getattr(response, "output_text", None) or ""
        if not text:
            text = self._extract_response_text(response)
        return self._parse_findings(text)

    def _build_prompt(self, context: ReviewContext, static_findings: list[Finding]) -> str:
        diff = context.diff_text or self._files_as_text(context)
        if len(diff) > self.config.max_diff_chars_for_llm:
            diff = diff[: self.config.max_diff_chars_for_llm] + "\n...[truncated]"

        static_json = [finding.model_dump(mode="json") for finding in static_findings[:50]]
        return json.dumps(
            {
                "task": "Review whether the AI-generated code is usable, safe, consistent with project conventions, and sufficiently tested.",
                "project_name": self.config.project_name,
                "changed_files": [file.path for file in context.changed_files],
                "static_findings": static_json,
                "diff_or_files": diff,
                "output_schema": {
                    "findings": [
                        {
                            "rule_id": "string, prefix with llm-",
                            "title": "short title",
                            "message": "specific explanation",
                            "severity": "info|low|medium|high|critical",
                            "category": "security|reliability|maintainability|testing|style|performance|llm",
                            "path": "optional file path",
                            "line": "optional integer",
                            "evidence": "short evidence",
                            "suggestion": "actionable fix",
                            "fix_patch": "optional unified diff patch",
                        }
                    ]
                },
                "review_rules": [
                    "Prefer actionable, non-duplicative findings.",
                    "Flag generated code that compiles but is not production usable.",
                    "Look for missing validation, authentication, authorization, resource limits, timeouts, and tests.",
                    "Do not invent line numbers. Omit line when uncertain.",
                    "Do not report purely stylistic opinions unless they violate project conventions.",
                ],
            },
            ensure_ascii=False,
        )

    @staticmethod
    def _files_as_text(context: ReviewContext) -> str:
        chunks: list[str] = []
        for file in context.changed_files:
            chunks.append(f"--- {file.path} ({file.language}) ---\n{file.content}")
        return "\n\n".join(chunks)

    @staticmethod
    def _extract_response_text(response: Any) -> str:
        try:
            parts: list[str] = []
            for item in response.output:
                for content in getattr(item, "content", []) or []:
                    text = getattr(content, "text", None)
                    if text:
                        parts.append(text)
            return "\n".join(parts)
        except Exception:
            return ""

    @staticmethod
    def _parse_findings(text: str) -> list[Finding]:
        if not text.strip():
            return []
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            start = text.find("{")
            end = text.rfind("}")
            if start < 0 or end < 0:
                return [
                    Finding(
                        rule_id="llm-unparseable-response",
                        title="LLM response could not be parsed",
                        message="The model returned non-JSON output. Re-run or inspect logs.",
                        severity=Severity.INFO,
                        category=Category.LLM,
                        source="llm",
                    )
                ]
            data = json.loads(text[start : end + 1])
        raw_findings = data.get("findings", []) if isinstance(data, dict) else []
        findings: list[Finding] = []
        for raw in raw_findings:
            if not isinstance(raw, dict):
                continue
            raw.setdefault("source", "llm")
            raw.setdefault("rule_id", "llm-general")
            raw.setdefault("category", "llm")
            raw.setdefault("severity", "medium")
            try:
                finding = Finding.model_validate(raw)
            except Exception:
                continue
            if not finding.rule_id.startswith("llm-"):
                finding.rule_id = f"llm-{finding.rule_id}"
            findings.append(finding)
        return findings
