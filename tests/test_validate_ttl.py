"""TASK-091: the CI command validates changed Turtle files (FR-015, adr-027)."""

import contextlib
import io
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from shacl_helper import FIXTURES, ONTOLOGY

from bible_ontology import validate_ttl

REPO = Path(__file__).resolve().parents[1]


def run(root: Path, *args: str) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = validate_ttl.main(list(args), root=root)
    return code, out.getvalue()


class ValidateTtlTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        shutil.copytree(ONTOLOGY, self.root / "ontology")
        shutil.copytree(FIXTURES, self.root / "tests" / "fixtures" / "shapes")

    def edit(self, relative: str, text: str, append=True) -> str:
        path = self.root / relative
        path.write_text((path.read_text(encoding="utf-8") if append else "") + text, encoding="utf-8")
        return relative

    def test_untouched_files_pass(self):
        code, out = run(
            self.root,
            "ontology/core.ttl",
            "ontology/shapes/core.ttl",
            "tests/fixtures/shapes/core/missing-source.ttl",
            "tests/fixtures/shapes/core/base.ttl",
            "tests/fixtures/shapes/all/conforming.ttl",
        )
        self.assertEqual((code, out.splitlines()[-1]), (0, "5 of 5 files pass"))

    def test_a_file_that_does_not_parse_fails(self):
        path = self.edit("ontology/core.ttl", "this is not turtle .", append=True)
        code, out = run(self.root, path)
        self.assertEqual(code, 1)
        self.assertIn("does not parse", out)

    def test_an_ontology_file_with_a_violation_fails_and_names_the_rule(self):
        path = self.edit(
            "ontology/core.ttl",
            "\n<urn:x:claim> a <https://gamug.github.io/bible-ontology/ns#Claim> .\n",
        )
        code, out = run(self.root, path)
        self.assertEqual(code, 1)
        self.assertIn("(Violation)", out)

    def test_a_malformed_shapes_file_fails(self):
        path = self.edit(
            "ontology/shapes/core.ttl",
            "\n<urn:x:shape> a <http://www.w3.org/ns/shacl#NodeShape> ;"
            ' <http://www.w3.org/ns/shacl#minCount> "many" .\n',
        )
        code, out = run(self.root, path)
        self.assertEqual(code, 1)
        self.assertIn("not well-formed SHACL", out)

    def test_a_fixture_whose_result_differs_from_the_table_fails(self):
        shutil.copy(
            self.root / "tests/fixtures/shapes/core/conforming.ttl",
            self.root / "tests/fixtures/shapes/core/missing-source.ttl",
        )
        code, out = run(self.root, "tests/fixtures/shapes/core/missing-source.ttl")
        self.assertEqual(code, 1)
        self.assertIn("expected", out)

    def test_a_fixture_with_no_table_entry_fails(self):
        shutil.copy(
            self.root / "tests/fixtures/shapes/core/conforming.ttl",
            self.root / "tests/fixtures/shapes/core/brand-new.ttl",
        )
        code, out = run(self.root, "tests/fixtures/shapes/core/brand-new.ttl")
        self.assertEqual(code, 1)
        self.assertIn("no entry for core/brand-new", out)

    def test_no_changed_file_passes_and_says_so(self):
        git = ["git", "-c", "user.name=t", "-c", "user.email=t@t"]
        subprocess.run([*git[:1], "init", "-q", "-b", "main"], cwd=self.root, check=True)
        subprocess.run(["git", "add", "-A"], cwd=self.root, check=True)
        subprocess.run([*git, "commit", "-q", "-m", "x"], cwd=self.root, check=True)
        code, out = run(self.root, "--base", "HEAD")
        self.assertEqual((code, out), (0, "No Turtle file changed: nothing to validate.\n"))

    def test_the_diff_picks_only_the_changed_turtle_files(self):
        git = ["git", "-c", "user.name=t", "-c", "user.email=t@t"]
        subprocess.run([*git[:1], "init", "-q", "-b", "main"], cwd=self.root, check=True)
        subprocess.run(["git", "add", "-A"], cwd=self.root, check=True)
        subprocess.run([*git, "commit", "-q", "-m", "x"], cwd=self.root, check=True)
        self.edit("ontology/core.ttl", "\n# a comment\n")
        (self.root / "notes.md").write_text("x", encoding="utf-8")
        subprocess.run(["git", "add", "-A"], cwd=self.root, check=True)
        subprocess.run([*git, "commit", "-q", "-m", "y"], cwd=self.root, check=True)
        code, out = run(self.root, "--base", "HEAD~1")
        self.assertEqual((code, out.splitlines()), (0, ["ok   ontology/core.ttl", "1 of 1 files pass"]))

    def test_all_passes_on_the_real_repository(self):
        code, out = run(REPO, "--all")
        self.assertEqual(code, 0, out)


if __name__ == "__main__":
    unittest.main()


class WholeGraphTest(unittest.TestCase):
    """`--graph <folder>` checks all the Turtle files of a folder together with the ontology (adr-036)."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        shutil.copytree(ONTOLOGY, self.root / "ontology")
        shutil.copytree(FIXTURES, self.root / "tests" / "fixtures" / "shapes")

    def graph_folder(self, name: str) -> Path:
        folder = self.root / "staged"
        folder.mkdir()
        shutil.copy(self.root / "tests" / "fixtures" / "shapes" / "all" / name, folder / "part.ttl")
        return folder

    def test_a_conforming_graph_passes(self):
        code, out = run(self.root, "--graph", str(self.graph_folder("conforming.ttl")))
        self.assertEqual((code, out.splitlines()[-1].endswith("0 violations")), (0, True))

    def test_a_violation_fails(self):
        folder = self.graph_folder("conforming.ttl")
        (folder / "bad.ttl").write_text(
            "<urn:x:claim> a <https://gamug.github.io/bible-ontology/ns#Claim> .\n", encoding="utf-8"
        )
        code, out = run(self.root, "--graph", str(folder))
        self.assertEqual(code, 1)
        self.assertIn("FAIL", out)

    def test_an_empty_folder_fails(self):
        (self.root / "empty").mkdir()
        self.assertEqual(run(self.root, "--graph", str(self.root / "empty"))[0], 1)
