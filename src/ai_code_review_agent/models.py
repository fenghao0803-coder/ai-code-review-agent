from __future__ import annotations

from enum import StrEnum
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


class Severity(StrEnum):
    INFO = "info"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"

    @property
    def score(self) -> int:
        return {
            Severity.INFO: 0,
            Severity.LOW: 1,
            Severity.MEDIUM: 2,
            Severity.HIGH: 3,
            Severity.CRITICAL: 4,
        }[self]


class Category(StrEnum):
    SECURITY = "security"
    RELIABILITY = "reliability"
    MAINTAINABILITY = "maintainability"
    TESTING = "testing"
    STYLE = "style"
    PERFORMANCE = "performance"
    LLM = "llm"


class Finding(BaseModel):
    rule_id: str
    title: str
    message: str
    severity: Severity = Severity.LOW
    category: Category = Category.MAINTAINABILITY
    path: str | None = None
    line: int | None = None
    column: int | None = None
    evidence: str | None = None
    suggestion: str | None = None
    fix_patch: str | None = None
    source: Literal["static", "llm", "test-generator"] = "static"

    def location(self) -> str:
        if not self.path:
            return "repository"
        if self.line is None:
            return self.path
        if self.column is None:
            return f"{self.path}:{self.line}"
        return f"{self.path}:{self.line}:{self.column}"


class FileSnapshot(BaseModel):
    path: str
    content: str
    language: str
    changed: bool = True


class ReviewContext(BaseModel):
    repo_path: Path
    base_ref: str | None = None
    head_ref: str | None = None
    mode: Literal["diff", "all"] = "diff"
    changed_files: list[FileSnapshot] = Field(default_factory=list)
    diff_text: str = ""

    @field_validator("repo_path")
    @classmethod
    def resolve_repo_path(cls, value: Path) -> Path:
        return value.expanduser().resolve()


class TestSuggestion(BaseModel):
    path: str
    content: str
    reason: str


class ReviewResult(BaseModel):
    ok: bool
    summary: str
    findings: list[Finding] = Field(default_factory=list)
    test_suggestions: list[TestSuggestion] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)

    def worst_severity(self) -> Severity:
        if not self.findings:
            return Severity.INFO
        return max((finding.severity for finding in self.findings), key=lambda sev: sev.score)

    def count_by_severity(self) -> dict[str, int]:
        counts = {severity.value: 0 for severity in Severity}
        for finding in self.findings:
            counts[finding.severity.value] += 1
        return counts
