import importlib.machinery
import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


def load_module():
    path = os.environ.get(
        "NAME_LEDGER_LINT_PATH",
        str(Path(__file__).resolve().parents[1] / "scripts" / "markdown-lint"),
    )
    loader = importlib.machinery.SourceFileLoader("markdown_lint", path)
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


VALID = """# Title

Intro paragraph.

## Section

| Column | Other |
| --- | --- |
| one | two |

```sh
echo fenced
```
"""


class MarkdownLintTests(unittest.TestCase):
    def setUp(self):
        self.module = load_module()

    def rules(self, text):
        return {rule for _, rule, _ in self.module.check_text(text)}

    def test_valid_document_has_no_violations(self):
        self.assertEqual(self.module.check_text(VALID), [])

    def test_detects_crlf(self):
        self.assertIn("crlf", self.rules("# Title\r\n\r\ntext\n"))

    def test_detects_trailing_whitespace_and_tabs(self):
        self.assertEqual(
            self.rules("# Title\n\nline with space at end \n"),
            {"trailing-whitespace"},
        )
        self.assertEqual(
            self.rules("# Title\n\nline\twith tab\n"),
            {"tab"},
        )

    def test_detects_final_newline_problems(self):
        self.assertIn("final-newline", self.rules("# Title\n\ntext"))
        self.assertIn("final-newline", self.rules("# Title\n\ntext\n\n"))

    def test_detects_heading_shape_errors(self):
        self.assertIn("heading-space", self.rules("#Title\n"))
        self.assertIn("heading-empty", self.rules("#\n"))
        self.assertIn("heading-h1-position", self.rules("text\n\n# Title\n"))
        self.assertIn("heading-h1-count", self.rules("# One\n\ntext\n\n# Two\n"))
        self.assertIn("heading-h1-count", self.rules("text only\nno heading\n"))

    def test_detects_heading_progression_errors(self):
        self.assertIn("heading-level", self.rules("# Title\n\n### Jump\n"))
        self.assertIn("heading-separation", self.rules("# Title\ntext\n## Heading\n"))

    def test_detects_setext_heading(self):
        self.assertIn("setext-heading", self.rules("# Title\n\ntext\nTitle\n====\n"))
        self.assertIn("setext-heading", self.rules("# Title\n\ntext\nSubtitle\n----\n"))

    def test_reports_delimiter_row_message(self):
        violations = self.module.check_text("# T\n\n| a | b |\n| wrong | wrong |\n")
        self.assertTrue(any("not a delimiter row" in message for _, _, message in violations))

    def test_reports_missing_fence_language_message(self):
        violations = self.module.check_text("# T\n\n```\ncode\n```\n")
        self.assertTrue(any("no language tag" in message for _, _, message in violations))

    def test_detects_fence_errors(self):
        self.assertIn("fence-language", self.rules("# T\n\n```\ncode\n```\n"))
        self.assertIn("fence-language", self.rules("# T\n\n```two words\ncode\n```\n"))
        self.assertIn("fence-separation", self.rules("# T\ntext\n```sh\nls\n```\n"))
        self.assertIn("fence-close", self.rules("# T\n\n```sh\nls\n~~~\n"))
        self.assertIn("fence-close", self.rules("# T\n\n```sh\nls\n"))

    def test_detects_table_errors(self):
        self.assertIn("table-shape", self.rules("# T\n\n| a | b |\nno delimiter\n"))
        self.assertIn("table-shape", self.rules("# T\n\n| a | b |\n| wrong |\n"))
        self.assertIn(
            "table-shape",
            self.rules("# T\n\n| a | b |\n| --- | --- |\n| one |\n"),
        )

    def test_detects_table_separation_errors(self):
        self.assertIn("table-separation", self.rules("# T\n\ntext\n| a | b |\n| --- | --- |\n"))
        self.assertIn(
            "table-separation",
            self.rules("# T\n\n| a | b |\n| --- | --- |\n| x | y |\ntrailing\n"),
        )

    def test_fence_content_is_not_linted(self):
        self.assertEqual(
            self.module.check_text("# T\n\n```sh\n| broken table\n###Heading\n```\n"),
            [],
        )

    def test_whitespace_rules_apply_inside_fences(self):
        self.assertEqual(
            self.rules("# T\n\n```sh\ncode line \n```\n"),
            {"trailing-whitespace"},
        )

class MarkdownCliTests(unittest.TestCase):
    """Command-line wrapper tests; excluded from mutation runs for speed."""

    def test_cli_passes_and_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            good = Path(tmp) / "good.md"
            bad = Path(tmp) / "bad.md"
            good.write_text(VALID, encoding="utf-8")
            bad.write_text("# Bad\n\ntext \n", encoding="utf-8")
            linter = load_module().__file__
            env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
            ok = subprocess.run(
                [sys.executable, linter, str(good)],
                capture_output=True, text=True, env=env,
            )
            self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
            self.assertIn("PASS", ok.stdout)
            fail = subprocess.run(
                [sys.executable, linter, str(bad)],
                capture_output=True, text=True, env=env,
            )
            self.assertEqual(fail.returncode, 1, fail.stdout + fail.stderr)
            self.assertIn("FAIL", fail.stdout)


if __name__ == "__main__":
    unittest.main()
