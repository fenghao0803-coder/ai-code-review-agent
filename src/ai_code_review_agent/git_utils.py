from __future__ import annotations

import subprocess
from pathlib import Path

import pathspec

from ai_code_review_agent.config import AgentConfig
from ai_code_review_agent.language import detect_language
from ai_code_review_agent.models import FileSnapshot, ReviewContext


class GitError(RuntimeError):
    pass


def run_git(repo_path: Path, args: list[str], check: bool = True) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(
        ["git", *args],
        cwd=repo_path,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if check and proc.returncode != 0:
        raise GitError(proc.stderr.strip() or f"git {' '.join(args)} failed")
    return proc


def is_git_repo(repo_path: Path) -> bool:
    proc = subprocess.run(
        ["git", "rev-parse", "--is-inside-work-tree"],
        cwd=repo_path,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    return proc.returncode == 0 and proc.stdout.strip() == "true"


def _make_spec(patterns: list[str]) -> pathspec.PathSpec:
    return pathspec.PathSpec.from_lines("gitwildmatch", patterns)


def should_include(path: str, config: AgentConfig) -> bool:
    normalized = path.replace("\\", "/")
    include_spec = _make_spec(config.include_globs)
    exclude_spec = _make_spec(config.exclude_globs)
    return include_spec.match_file(normalized) and not exclude_spec.match_file(normalized)


def list_candidate_files(repo_path: Path, config: AgentConfig) -> list[str]:
    files: list[str] = []
    for path in repo_path.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(repo_path).as_posix()
        if should_include(rel, config):
            files.append(rel)
    return sorted(files)


def changed_files(repo_path: Path, base_ref: str | None, head_ref: str | None, config: AgentConfig) -> list[str]:
    if not is_git_repo(repo_path):
        return list_candidate_files(repo_path, config)

    if base_ref and head_ref:
        proc = run_git(repo_path, ["diff", "--name-only", f"{base_ref}...{head_ref}"])
    elif base_ref:
        proc = run_git(repo_path, ["diff", "--name-only", base_ref])
    else:
        proc = run_git(repo_path, ["diff", "--name-only", "HEAD"], check=False)
        names = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
        untracked = run_git(repo_path, ["ls-files", "--others", "--exclude-standard"], check=False)
        names.extend(line.strip() for line in untracked.stdout.splitlines() if line.strip())
        return sorted(path for path in set(names) if should_include(path, config))

    return sorted(path for path in proc.stdout.splitlines() if path and should_include(path, config))


def git_diff(repo_path: Path, base_ref: str | None, head_ref: str | None, paths: list[str]) -> str:
    if not is_git_repo(repo_path):
        return ""
    if not paths:
        return ""
    if base_ref and head_ref:
        args = ["diff", "--unified=80", f"{base_ref}...{head_ref}", "--", *paths]
    elif base_ref:
        args = ["diff", "--unified=80", base_ref, "--", *paths]
    else:
        args = ["diff", "--unified=80", "HEAD", "--", *paths]
    proc = run_git(repo_path, args, check=False)
    return proc.stdout


def read_file_snapshot(repo_path: Path, rel_path: str, config: AgentConfig, changed: bool = True) -> FileSnapshot | None:
    path = repo_path / rel_path
    if not path.exists() or not path.is_file():
        return None
    if path.stat().st_size > config.max_file_bytes:
        return None
    try:
        content = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return None
    return FileSnapshot(path=rel_path, content=content, language=detect_language(rel_path), changed=changed)


def build_context(
    repo_path: Path,
    config: AgentConfig,
    base_ref: str | None = None,
    head_ref: str | None = None,
    mode: str = "diff",
) -> ReviewContext:
    repo_path = repo_path.expanduser().resolve()
    if mode == "all":
        paths = list_candidate_files(repo_path, config)
    else:
        paths = changed_files(repo_path, base_ref, head_ref, config)
        if not paths:
            paths = list_candidate_files(repo_path, config)

    snapshots = [read_file_snapshot(repo_path, path, config, changed=True) for path in paths]
    files = [snapshot for snapshot in snapshots if snapshot is not None]
    diff = git_diff(repo_path, base_ref, head_ref, [file.path for file in files]) if mode == "diff" else ""
    return ReviewContext(
        repo_path=repo_path,
        base_ref=base_ref,
        head_ref=head_ref,
        mode="all" if mode == "all" else "diff",
        changed_files=files,
        diff_text=diff,
    )
