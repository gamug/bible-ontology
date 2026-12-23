"""adr-032: a pull request that touches only documents skips the full test suite in CI (FR-015)."""

import io
import subprocess
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory

from bible_ontology import ci_scope


def _git(root: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


class DocsOnlyTest(unittest.TestCase):
    def test_documents_alone_are_docs_only(self):
        paths = ["adr.md", ".sdd/TASKS.md", "docs/PRODUCT.md", "config.yaml", "docs/design/ontology-terms.md"]
        self.assertTrue(ci_scope.is_docs_only(paths))

    def test_any_code_or_data_file_makes_the_change_a_code_change(self):
        for other in (
            "src/bible_ontology/convert.py",
            "tests/test_x.py",
            "ontology/core.ttl",
            "pyproject.toml",
            "uv.lock",
            ".github/workflows/validators.yml",
            "sources.toml",
            "skills/sdd-init/scripts/a.py",
        ):
            with self.subTest(other=other):
                self.assertFalse(ci_scope.is_docs_only(["adr.md", other]))

    def test_a_markdown_file_in_a_code_folder_is_still_a_document(self):
        self.assertTrue(ci_scope.is_docs_only(["src/bible_ontology/README.md"]))

    def test_no_changed_files_is_not_docs_only(self):
        self.assertFalse(ci_scope.is_docs_only([]))

    def test_a_lookalike_name_is_not_a_document(self):
        for name in ("config.yaml.py", "docs.py", "notes.md.py", ".sdd.py", "my-config.yaml"):
            with self.subTest(name=name):
                self.assertFalse(ci_scope.is_docs_only([name]))


class MainTest(unittest.TestCase):
    def _repo(self, tmp: str, files: dict[str, str]) -> Path:
        root = Path(tmp)
        _git(root, "init", "-q", "-b", "master")
        _git(root, "config", "user.email", "a@example.invalid")
        _git(root, "config", "user.name", "a")
        (root / "base.txt").write_text("x", encoding="utf-8")
        _git(root, "add", "-A")
        _git(root, "commit", "-qm", "base")
        _git(root, "checkout", "-qb", "work")
        for name, text in files.items():
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text(text, encoding="utf-8")
        _git(root, "add", "-A")
        _git(root, "commit", "-qm", "work")
        return root

    def _run(self, root: Path, *args: str) -> str:
        out = io.StringIO()
        with redirect_stdout(out):
            code = ci_scope.main(list(args), root=root)
        self.assertEqual(code, 0)
        return out.getvalue().strip()

    def test_a_document_only_diff_prints_true(self):
        with TemporaryDirectory() as tmp:
            root = self._repo(tmp, {"adr.md": "a", "docs/x.md": "b"})
            self.assertEqual(self._run(root, "--base", "master"), "docs_only=true")

    def test_a_code_diff_prints_false(self):
        with TemporaryDirectory() as tmp:
            root = self._repo(tmp, {"adr.md": "a", "src/x.py": "b"})
            self.assertEqual(self._run(root, "--base", "master"), "docs_only=false")

    def test_no_base_means_the_full_suite(self):
        with TemporaryDirectory() as tmp:
            root = self._repo(tmp, {"adr.md": "a"})
            self.assertEqual(self._run(root), "docs_only=false")

    def test_an_unknown_base_means_the_full_suite(self):
        with TemporaryDirectory() as tmp:
            root = self._repo(tmp, {"adr.md": "a"})
            self.assertEqual(self._run(root, "--base", "nowhere"), "docs_only=false")


if __name__ == "__main__":
    unittest.main()
