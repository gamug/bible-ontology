"""TASK-107: the shared helper that reads the bytes of a whole output folder, and the guard over the converters."""

import ast
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from output_bytes import RERUN_CASES, folder_bytes, uncovered

from bible_ontology.convert import CONVERTERS

TESTS = Path(__file__).parent


class FolderBytesTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    def test_every_file_at_any_depth_by_its_posix_relative_path_in_sorted_order(self):
        (self.root / "b").mkdir()
        (self.root / "b" / "x.ttl").write_bytes(b"x\n")
        (self.root / "a.report.tsv").write_bytes(b"r\r\n")
        (self.root / "b" / "c").mkdir()
        (self.root / "b" / "c" / "y.ttl").write_bytes(b"")
        found = folder_bytes(self.root)
        self.assertEqual(list(found), ["a.report.tsv", "b/c/y.ttl", "b/x.ttl"])
        self.assertEqual(found["a.report.tsv"], b"r\r\n")  # the bytes are not changed

    def test_folders_are_not_entries_and_an_empty_or_missing_folder_gives_nothing(self):
        (self.root / "empty").mkdir()
        self.assertEqual(folder_bytes(self.root), {})
        self.assertEqual(folder_bytes(self.root / "missing"), {})

    def test_a_changed_byte_a_new_file_and_a_new_name_make_the_results_differ(self):
        (self.root / "a.ttl").write_bytes(b"1")
        before = folder_bytes(self.root)
        (self.root / "a.ttl").write_bytes(b"2")
        self.assertNotEqual(folder_bytes(self.root), before)
        (self.root / "a.ttl").write_bytes(b"1")
        (self.root / "b.ttl").write_bytes(b"1")
        self.assertNotEqual(folder_bytes(self.root), before)


class RerunGuardTest(unittest.TestCase):
    def test_every_registered_converter_has_a_rerun_case(self):
        self.assertEqual(uncovered(CONVERTERS), [])

    def test_a_converter_without_a_case_is_found(self):
        with mock.patch.dict(CONVERTERS, {"brand-new": lambda paths, source: {}}):
            self.assertEqual(uncovered(CONVERTERS), ["brand-new: no rerun case"])

    def test_a_case_whose_test_does_not_exist_is_found(self):
        broken = {**RERUN_CASES, "tipnr": ("test_tipnr_convert.py", "test_no_such_test")}
        self.assertEqual(uncovered(CONVERTERS, broken), ["tipnr: test_tipnr_convert.py has no test_no_such_test"])
        broken = {**RERUN_CASES, "tipnr": ("test_missing_file.py", "test_x")}
        self.assertEqual(uncovered(CONVERTERS, broken), ["tipnr: test_missing_file.py does not exist"])

    def test_a_case_for_a_converter_that_is_gone_is_found(self):
        extra = {**RERUN_CASES, "gone": ("test_tipnr_convert.py", "test_the_same_file_gives_the_same_bytes")}
        self.assertEqual(uncovered(CONVERTERS, extra), ["gone: a rerun case for a converter that is not registered"])

    def test_every_case_test_reads_the_folder_bytes_with_the_shared_helper(self):
        for name, (file, method) in RERUN_CASES.items():
            with self.subTest(converter=name):
                tree = ast.parse((TESTS / file).read_text(encoding="utf-8"))
                body = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == method)
                called = [n.func.id for n in ast.walk(body) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)]
                self.assertIn("folder_bytes", called, f"{file}::{method}")


if __name__ == "__main__":
    unittest.main()
