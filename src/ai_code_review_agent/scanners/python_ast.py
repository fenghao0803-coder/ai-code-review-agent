from __future__ import annotations

import ast
from dataclasses import dataclass
from typing import Any

from ai_code_review_agent.models import Category, Finding, ReviewContext, Severity
from ai_code_review_agent.scanners.base import Scanner


@dataclass(frozen=True)
class PythonRule:
    id: str
    title: str
    severity: Severity
    category: Category
    message: str
    suggestion: str


class PythonAstScanner(Scanner):
    def scan(self, context: ReviewContext) -> list[Finding]:
        findings: list[Finding] = []
        for file in context.changed_files:
            if file.language != "python":
                continue
            try:
                tree = ast.parse(file.content, filename=file.path)
            except SyntaxError as exc:
                findings.append(
                    Finding(
                        rule_id="python-syntax-error",
                        title="Python syntax error",
                        message=exc.msg,
                        severity=Severity.HIGH,
                        category=Category.RELIABILITY,
                        path=file.path,
                        line=exc.lineno,
                        column=exc.offset,
                        suggestion="Fix the syntax error before merging; generated code often misses imports, brackets, or indentation.",
                    )
                )
                continue
            findings.extend(self._visit_tree(file.path, tree))
        return findings

    def _visit_tree(self, path: str, tree: ast.AST) -> list[Finding]:
        visitor = _PythonSecurityVisitor(path)
        visitor.visit(tree)
        return visitor.findings


class _PythonSecurityVisitor(ast.NodeVisitor):
    def __init__(self, path: str) -> None:
        self.path = path
        self.findings: list[Finding] = []

    def visit_Call(self, node: ast.Call) -> Any:  # noqa: N802
        full_name = _call_name(node.func)
        short_name = full_name.split(".")[-1]

        if full_name in {"eval", "builtins.eval"} or short_name == "eval":
            self._add(
                node,
                PythonRule(
                    id="py-eval",
                    title="Dynamic eval used",
                    severity=Severity.CRITICAL,
                    category=Category.SECURITY,
                    message="eval() executes arbitrary Python code and is unsafe for AI-generated input handling.",
                    suggestion="Replace eval() with explicit parsing such as ast.literal_eval, json.loads, or a command dispatch table.",
                ),
            )
        elif full_name in {"exec", "builtins.exec"} or short_name == "exec":
            self._add(
                node,
                PythonRule(
                    id="py-exec",
                    title="Dynamic exec used",
                    severity=Severity.CRITICAL,
                    category=Category.SECURITY,
                    message="exec() executes arbitrary Python code and is rarely safe in application logic.",
                    suggestion="Remove exec(); use explicit functions, templates, or a constrained interpreter/sandbox.",
                ),
            )
        elif full_name in {"pickle.load", "pickle.loads", "dill.load", "dill.loads"}:
            self._add(
                node,
                PythonRule(
                    id="py-unsafe-deserialization",
                    title="Unsafe deserialization",
                    severity=Severity.HIGH,
                    category=Category.SECURITY,
                    message=f"{full_name} can execute code while deserializing untrusted data.",
                    suggestion="Use JSON or another safe serialization format for untrusted input; only unpickle trusted, authenticated data.",
                ),
            )
        elif full_name in {"yaml.load", "ruamel.yaml.load"} and not _has_safe_loader(node):
            self._add(
                node,
                PythonRule(
                    id="py-yaml-load-unsafe",
                    title="Unsafe YAML loading",
                    severity=Severity.HIGH,
                    category=Category.SECURITY,
                    message="yaml.load without SafeLoader can construct arbitrary Python objects.",
                    suggestion="Use yaml.safe_load() or yaml.load(..., Loader=yaml.SafeLoader).",
                ),
            )
        elif full_name in {"subprocess.call", "subprocess.run", "subprocess.Popen", "os.system"}:
            if full_name == "os.system" or _keyword_is_true(node, "shell"):
                self._add(
                    node,
                    PythonRule(
                        id="py-shell-command-injection",
                        title="Shell command injection risk",
                        severity=Severity.HIGH,
                        category=Category.SECURITY,
                        message=f"{full_name} with shell execution can be exploited if command data is influenced by users or model output.",
                        suggestion="Pass arguments as a list with shell=False, validate inputs, and avoid concatenating shell commands.",
                    ),
                )
        elif full_name in {"requests.get", "requests.post", "requests.put", "requests.patch", "requests.delete"}:
            if _keyword_is_false(node, "verify"):
                self._add(
                    node,
                    PythonRule(
                        id="py-requests-no-tls-verify",
                        title="TLS verification disabled",
                        severity=Severity.HIGH,
                        category=Category.SECURITY,
                        message="requests call disables TLS certificate verification.",
                        suggestion="Remove verify=False. For private CAs, configure a trusted CA bundle instead.",
                    ),
                )
            if not _has_keyword(node, "timeout"):
                self._add(
                    node,
                    PythonRule(
                        id="py-requests-no-timeout",
                        title="HTTP request without timeout",
                        severity=Severity.MEDIUM,
                        category=Category.RELIABILITY,
                        message="HTTP calls without timeout can hang workers indefinitely.",
                        suggestion="Add a short explicit timeout such as timeout=10 or a project-approved default.",
                    ),
                )
        elif full_name in {"hashlib.md5", "hashlib.sha1"}:
            self._add(
                node,
                PythonRule(
                    id="py-weak-hash",
                    title="Weak hash algorithm",
                    severity=Severity.MEDIUM,
                    category=Category.SECURITY,
                    message=f"{full_name} is weak for security-sensitive hashing.",
                    suggestion="Use SHA-256 or a password hashing function such as bcrypt/argon2 depending on the use case.",
                ),
            )
        elif full_name in {"tempfile.mktemp"}:
            self._add(
                node,
                PythonRule(
                    id="py-insecure-tempfile",
                    title="Insecure temporary file creation",
                    severity=Severity.HIGH,
                    category=Category.SECURITY,
                    message="tempfile.mktemp has race-condition risks.",
                    suggestion="Use tempfile.NamedTemporaryFile or tempfile.mkstemp instead.",
                ),
            )
        elif full_name in {"input"}:
            self._add(
                node,
                PythonRule(
                    id="py-cli-input-review",
                    title="Interactive input in generated code",
                    severity=Severity.LOW,
                    category=Category.MAINTAINABILITY,
                    message="input() can break non-interactive CI, services, or agent execution environments.",
                    suggestion="Accept values through CLI arguments, config files, environment variables, or injected dependencies.",
                ),
            )
        self.generic_visit(node)

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> Any:  # noqa: N802
        if node.type is None and not _handler_reraises(node):
            self._add(
                node,
                PythonRule(
                    id="py-bare-except",
                    title="Bare except block",
                    severity=Severity.MEDIUM,
                    category=Category.RELIABILITY,
                    message="Bare except hides errors such as KeyboardInterrupt/SystemExit and makes generated code hard to debug.",
                    suggestion="Catch a specific exception and log or re-raise unexpected failures.",
                ),
            )
        self.generic_visit(node)

    def _add(self, node: ast.AST, rule: PythonRule) -> None:
        self.findings.append(
            Finding(
                rule_id=rule.id,
                title=rule.title,
                message=rule.message,
                severity=rule.severity,
                category=rule.category,
                path=self.path,
                line=getattr(node, "lineno", None),
                column=getattr(node, "col_offset", None),
                suggestion=rule.suggestion,
            )
        )


def _call_name(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = _call_name(node.value)
        return f"{base}.{node.attr}" if base else node.attr
    return ""


def _has_keyword(node: ast.Call, name: str) -> bool:
    return any(keyword.arg == name for keyword in node.keywords)


def _keyword_is_true(node: ast.Call, name: str) -> bool:
    for keyword in node.keywords:
        if keyword.arg == name and isinstance(keyword.value, ast.Constant):
            return keyword.value.value is True
    return False


def _keyword_is_false(node: ast.Call, name: str) -> bool:
    for keyword in node.keywords:
        if keyword.arg == name and isinstance(keyword.value, ast.Constant):
            return keyword.value.value is False
    return False


def _has_safe_loader(node: ast.Call) -> bool:
    for keyword in node.keywords:
        if keyword.arg != "Loader":
            continue
        value_name = _call_name(keyword.value)
        if value_name.endswith("SafeLoader") or value_name.endswith("CSafeLoader"):
            return True
    return False


def _handler_reraises(node: ast.ExceptHandler) -> bool:
    return any(isinstance(child, ast.Raise) for child in ast.walk(node))
