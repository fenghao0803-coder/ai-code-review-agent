from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field, field_validator

from ai_code_review_agent.models import Severity


class ForbiddenPattern(BaseModel):
    id: str
    pattern: str
    severity: Severity = Severity.LOW
    message: str


class ConventionConfig(BaseModel):
    line_length: int = 120
    require_tests_for_changed_code: bool = True
    test_file_patterns: dict[str, list[str]] = Field(default_factory=dict)
    forbidden_patterns: list[ForbiddenPattern] = Field(default_factory=list)


class LLMConfig(BaseModel):
    provider: str = "openai"
    model: str = "gpt-5.5-mini"
    enabled_by_default: bool = False
    temperature: float = 0.0


class AgentConfig(BaseModel):
    project_name: str = "project"
    fail_on_severity: Severity = Severity.HIGH
    max_file_bytes: int = 200_000
    max_diff_chars_for_llm: int = 60_000
    include_globs: list[str] = Field(default_factory=lambda: ["**/*"])
    exclude_globs: list[str] = Field(
        default_factory=lambda: [
            ".git/**",
            ".venv/**",
            "node_modules/**",
            "dist/**",
            "build/**",
            "coverage/**",
        ]
    )
    conventions: ConventionConfig = Field(default_factory=ConventionConfig)
    llm: LLMConfig = Field(default_factory=LLMConfig)

    @field_validator("max_file_bytes", "max_diff_chars_for_llm")
    @classmethod
    def positive(cls, value: int) -> int:
        if value <= 0:
            raise ValueError("must be positive")
        return value


def load_config(path: Path | None) -> AgentConfig:
    if path is None:
        for candidate in (Path("code_review_agent.yaml"), Path(".code_review_agent.yaml")):
            if candidate.exists():
                path = candidate
                break
    if path is None or not path.exists():
        return AgentConfig()

    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(raw, dict):
        raise ValueError(f"Config file must contain a YAML mapping: {path}")
    return AgentConfig.model_validate(raw)


def deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged
