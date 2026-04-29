from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console

from ai_code_review_agent.config import load_config
from ai_code_review_agent.agent import ReviewAgent
from ai_code_review_agent.reporting import Reporter

app = typer.Typer(help="Review AI-generated code for usability, safety, conventions, and tests.")
console = Console()


@app.command()
def review(
    repo: Annotated[Path, typer.Option("--repo", "-r", help="Repository path to review.")] = Path("."),
    config: Annotated[Path | None, typer.Option("--config", "-c", help="Path to YAML config.")] = None,
    base: Annotated[str | None, typer.Option("--base", help="Base git ref for diff mode.")] = None,
    head: Annotated[str | None, typer.Option("--head", help="Head git ref for diff mode.")] = None,
    all_files: Annotated[bool, typer.Option("--all", help="Scan all matching files instead of only changed files.")] = False,
    llm: Annotated[bool, typer.Option("--llm/--no-llm", help="Enable optional LLM review.")] = False,
    write_tests: Annotated[bool, typer.Option("--write-tests", help="Write starter test files when tests are missing.")] = False,
    overwrite_tests: Annotated[bool, typer.Option("--overwrite-tests", help="Overwrite generated test files if they already exist.")] = False,
    output: Annotated[Path | None, typer.Option("--output", "-o", help="Report output path.")] = None,
    fmt: Annotated[str, typer.Option("--format", help="Report format: human, json, markdown, sarif.")] = "human",
) -> None:
    """Run a review and exit non-zero when the configured severity threshold is reached."""
    agent_config = load_config(config)
    if not llm and agent_config.llm.enabled_by_default:
        llm = True

    agent = ReviewAgent(agent_config)
    result = agent.review(
        repo_path=repo,
        base_ref=base,
        head_ref=head,
        mode="all" if all_files else "diff",
        use_llm=llm,
        write_tests=write_tests,
        overwrite_tests=overwrite_tests,
    )
    reporter = Reporter(console)

    if fmt == "human":
        reporter.print_human(result)
    else:
        if output is None:
            console.print(result.model_dump_json(indent=2) if fmt == "json" else Reporter.to_markdown(result))
        else:
            reporter.write(result, output, fmt)
            console.print(f"Report written to {output}")

    if output and fmt == "human":
        reporter.write(result, output, "markdown")
        console.print(f"Markdown report written to {output}")

    raise typer.Exit(code=0 if result.ok else 1)


@app.command()
def init_config(path: Annotated[Path, typer.Option("--path", "-p", help="Config path to create.")] = Path("code_review_agent.yaml")) -> None:
    """Create a starter configuration file."""
    if path.exists():
        console.print(f"[red]Config already exists:[/red] {path}")
        raise typer.Exit(code=1)
    sample = Path(__file__).resolve().parents[2] / "code_review_agent.yaml"
    if sample.exists():
        path.write_text(sample.read_text(encoding="utf-8"), encoding="utf-8")
    else:
        path.write_text("project_name: my-project\nfail_on_severity: high\n", encoding="utf-8")
    console.print(f"Created {path}")


if __name__ == "__main__":
    app()
