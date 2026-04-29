from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.table import Table

from ai_code_review_agent.models import Finding, ReviewResult, Severity


class Reporter:
    def __init__(self, console: Console | None = None) -> None:
        self.console = console or Console()

    def print_human(self, result: ReviewResult) -> None:
        counts = result.count_by_severity()
        self.console.print(f"[bold]{result.summary}[/bold]")
        self.console.print(
            "Findings: "
            + ", ".join(f"{severity}={count}" for severity, count in counts.items() if count)
        )
        if not result.findings:
            self.console.print("[green]No findings.[/green]")
            return

        table = Table(show_header=True, header_style="bold")
        table.add_column("Severity")
        table.add_column("Rule")
        table.add_column("Location")
        table.add_column("Message")
        table.add_column("Suggestion")
        for finding in sorted(result.findings, key=lambda item: item.severity.score, reverse=True):
            table.add_row(
                self._severity_style(finding.severity),
                finding.rule_id,
                finding.location(),
                finding.message,
                finding.suggestion or "",
            )
        self.console.print(table)

        if result.test_suggestions:
            self.console.print("\n[bold]Generated test suggestions[/bold]")
            for suggestion in result.test_suggestions:
                self.console.print(f"- {suggestion.path}: {suggestion.reason}")

    def write(self, result: ReviewResult, output: Path, fmt: str) -> None:
        output.parent.mkdir(parents=True, exist_ok=True)
        if fmt == "json":
            output.write_text(result.model_dump_json(indent=2), encoding="utf-8")
        elif fmt == "markdown":
            output.write_text(self.to_markdown(result), encoding="utf-8")
        elif fmt == "sarif":
            output.write_text(json.dumps(self.to_sarif(result), indent=2), encoding="utf-8")
        else:
            raise ValueError(f"Unsupported report format: {fmt}")

    @staticmethod
    def to_markdown(result: ReviewResult) -> str:
        lines = ["# AI Code Review Report", "", result.summary, ""]
        counts = result.count_by_severity()
        lines.extend(["## Severity counts", ""])
        for severity, count in counts.items():
            lines.append(f"- **{severity}**: {count}")
        lines.extend(["", "## Findings", ""])
        if not result.findings:
            lines.append("No findings.")
        else:
            for finding in sorted(result.findings, key=lambda item: item.severity.score, reverse=True):
                lines.extend(
                    [
                        f"### {finding.severity.upper()} · {finding.title}",
                        "",
                        f"- **Rule**: `{finding.rule_id}`",
                        f"- **Category**: `{finding.category}`",
                        f"- **Location**: `{finding.location()}`",
                        f"- **Message**: {finding.message}",
                    ]
                )
                if finding.evidence:
                    lines.append(f"- **Evidence**: `{finding.evidence}`")
                if finding.suggestion:
                    lines.append(f"- **Suggestion**: {finding.suggestion}")
                if finding.fix_patch:
                    lines.extend(["", "```diff", finding.fix_patch, "```"])
                lines.append("")
        if result.test_suggestions:
            lines.extend(["## Test suggestions", ""])
            for suggestion in result.test_suggestions:
                lines.extend(
                    [
                        f"### `{suggestion.path}`",
                        "",
                        suggestion.reason,
                        "",
                        "```",
                        suggestion.content,
                        "```",
                        "",
                    ]
                )
        return "\n".join(lines).rstrip() + "\n"

    @staticmethod
    def to_sarif(result: ReviewResult) -> dict[str, Any]:
        rules: dict[str, dict[str, Any]] = {}
        sarif_results: list[dict[str, Any]] = []
        for finding in result.findings:
            rules.setdefault(
                finding.rule_id,
                {
                    "id": finding.rule_id,
                    "name": finding.title,
                    "shortDescription": {"text": finding.title},
                    "fullDescription": {"text": finding.message},
                    "help": {"text": finding.suggestion or finding.message},
                },
            )
            location: dict[str, Any] = {
                "physicalLocation": {
                    "artifactLocation": {"uri": finding.path or "repository"},
                }
            }
            if finding.line:
                location["physicalLocation"]["region"] = {"startLine": finding.line}
                if finding.column:
                    location["physicalLocation"]["region"]["startColumn"] = finding.column
            sarif_results.append(
                {
                    "ruleId": finding.rule_id,
                    "level": _sarif_level(finding.severity),
                    "message": {"text": finding.message},
                    "locations": [location],
                }
            )
        return {
            "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
            "version": "2.1.0",
            "runs": [
                {
                    "tool": {
                        "driver": {
                            "name": "AI Code Review Agent",
                            "informationUri": "https://github.com/your-org/ai-code-review-agent",
                            "rules": list(rules.values()),
                        }
                    },
                    "results": sarif_results,
                }
            ],
        }

    @staticmethod
    def _severity_style(severity: Severity) -> str:
        if severity in {Severity.CRITICAL, Severity.HIGH}:
            return f"[red]{severity}[/red]"
        if severity == Severity.MEDIUM:
            return f"[yellow]{severity}[/yellow]"
        if severity == Severity.LOW:
            return f"[blue]{severity}[/blue]"
        return str(severity)


def _sarif_level(severity: Severity) -> str:
    if severity in {Severity.CRITICAL, Severity.HIGH}:
        return "error"
    if severity == Severity.MEDIUM:
        return "warning"
    return "note"
