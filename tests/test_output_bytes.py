"""TASK-107: the shared helper that reads the bytes of a whole output folder, and the guard over the converters."""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from output_bytes import RERUN_CASES, TESTS, compares_folder_bytes, folder_bytes, uncovered

from bible_ontology.convert import CONVERTERS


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

    def test_every_case_test_asserts_equal_folder_bytes(self):
        for name, (file, method) in RERUN_CASES.items():
            with self.subTest(converter=name):
                self.assertTrue(
                    compares_folder_bytes((TESTS / file).read_text(encoding="utf-8"), method), f"{file}::{method}"
                )

    def test_the_check_accepts_an_equality_with_a_folder_bytes_call_in_its_arguments(self):
        for compare in (
            "self.assertEqual(folder_bytes(a), first)",
            "self.assertEqual(first, folder_bytes(a))",
            "self.assertDictEqual(folder_bytes(a), folder_bytes(b))",
            "assert folder_bytes(a) == first",
        ):
            with self.subTest(compare=compare):
                self.assertTrue(compares_folder_bytes(f"def test_x(self):\n    first = 1\n    {compare}\n", "test_x"))

    def test_the_check_refuses_a_bare_call_an_inline_comprehension_and_no_comparison(self):
        for body in (
            "folder_bytes(a)",
            "first = folder_bytes(a)\n    self.assertEqual(1, 1)",
            "self.assertEqual({p.name: p.read_bytes() for p in a.rglob('*')}, first)",
            "self.assertEqual(first, {p.name: p.read_bytes() for p in a.rglob('*')})",
            "first = folder_bytes(a)\n    self.assertEqual(first, first)",
            "self.assertTrue(folder_bytes(a))",
            "assert folder_bytes(a) != first",
        ):
            with self.subTest(body=body):
                self.assertFalse(compares_folder_bytes(f"def test_x(self):\n    {body}\n", "test_x"))
        self.assertFalse(compares_folder_bytes("def test_y(self):\n    assert folder_bytes(a) == b\n", "test_x"))


if __name__ == "__main__":
    unittest.main()
