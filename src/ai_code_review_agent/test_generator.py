from __future__ import annotations

import ast
from pathlib import Path

from ai_code_review_agent.models import FileSnapshot, Finding, TestSuggestion


class TestGenerator:
    """Creates conservative test skeletons for changed files.

    The generated tests are intentionally marked with TODO/xfail-like placeholders by default
    so they do not create a false sense of coverage. Use them as a starting point, or ask an
    LLM to fill the assertions after reviewing business requirements.
    """

    def generate(self, files: list[FileSnapshot], findings: list[Finding]) -> list[TestSuggestion]:
        suggestions: list[TestSuggestion] = []
        paths_with_missing_tests = {
            finding.path
            for finding in findings
            if finding.rule_id == "tests-missing-for-changed-code" and finding.path
        }
        for file in files:
            if file.path not in paths_with_missing_tests:
                continue
            suggestion = self._suggest_for_file(file)
            if suggestion:
                suggestions.append(suggestion)
        return suggestions

    def write(self, repo_path: Path, suggestions: list[TestSuggestion], overwrite: bool = False) -> list[str]:
        written: list[str] = []
        for suggestion in suggestions:
            target = repo_path / suggestion.path
            if target.exists() and not overwrite:
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(suggestion.content, encoding="utf-8")
            written.append(suggestion.path)
        return written

    def _suggest_for_file(self, file: FileSnapshot) -> TestSuggestion | None:
        if file.language == "python":
            return self._python_test(file)
        if file.language == "javascript":
            return self._js_test(file, suffix="js")
        if file.language == "typescript":
            return self._js_test(file, suffix="ts")
        return None

    @staticmethod
    def _python_test(file: FileSnapshot) -> TestSuggestion | None:
        try:
            tree = ast.parse(file.content)
        except SyntaxError:
            return None
        functions = [node.name for node in tree.body if isinstance(node, ast.FunctionDef) and not node.name.startswith("_")]
        classes = [node.name for node in tree.body if isinstance(node, ast.ClassDef) and not node.name.startswith("_")]
        stem = Path(file.path).stem
        module = Path(file.path).with_suffix("").as_posix().replace("/", ".")
        if module.startswith("src."):
            module = module.removeprefix("src.")
        target_path = f"tests/test_{stem}.py"
        imports = functions + classes
        import_line = f"from {module} import {', '.join(imports)}" if imports else f"import {module}"
        test_cases: list[str] = []
        if functions:
            for name in functions[:6]:
                test_cases.append(
                    f"def test_{name}_happy_path():\n"
                    f"    # TODO: arrange realistic inputs for {name}\n"
                    f"    # result = {name}(...)\n"
                    f"    # assert result == ...\n"
                    f"    assert callable({name})\n"
                )
                test_cases.append(
                    f"def test_{name}_rejects_invalid_input():\n"
                    f"    # TODO: assert invalid/edge inputs are handled safely for {name}\n"
                    f"    assert callable({name})\n"
                )
        elif classes:
            for name in classes[:4]:
                test_cases.append(
                    f"def test_{name}_can_be_constructed_or_documented():\n"
                    f"    # TODO: construct {name} with valid dependencies and assert behavior\n"
                    f"    assert {name} is not None\n"
                )
        else:
            test_cases.append(
                "def test_module_contract():\n"
                "    # TODO: add assertions for the public behavior of this module\n"
                "    assert True\n"
            )
        content = (
            "\"\"\"Generated starter tests. Replace TODOs with project-specific assertions.\"\"\"\n\n"
            f"{import_line}\n\n\n"
            + "\n\n".join(test_cases)
            + "\n"
        )
        return TestSuggestion(
            path=target_path,
            content=content,
            reason=f"No matching tests were found for {file.path}; generated pytest starter tests.",
        )

    @staticmethod
    def _js_test(file: FileSnapshot, suffix: str) -> TestSuggestion:
        stem = Path(file.path).stem
        target_path = f"tests/{stem}.test.{suffix}"
        relative_import = Path(file.path).with_suffix("").as_posix()
        content = (
            "import { describe, expect, it } from 'vitest';\n"
            f"import * as subject from '../{relative_import}';\n\n"
            f"describe('{stem}', () => {{\n"
            "  it('has an explicit public contract', () => {\n"
            "    // TODO: replace this smoke test with behavior-focused assertions.\n"
            "    expect(subject).toBeDefined();\n"
            "  });\n\n"
            "  it('handles invalid or edge inputs safely', () => {\n"
            "    // TODO: assert validation, error handling, and boundary cases.\n"
            "    expect(subject).toBeDefined();\n"
            "  });\n"
            "});\n"
        )
        return TestSuggestion(
            path=target_path,
            content=content,
            reason=f"No matching tests were found for {file.path}; generated Vitest starter tests.",
        )
