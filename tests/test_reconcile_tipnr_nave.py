"""TASK-082: TIPNR and Nave's say what they read, wrote and left out, and a lost record fails (FR-014, adr-025)."""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from nave_text import document as nave_document
from nave_text import lines
from tipnr_text import document as tipnr_document
from tipnr_text import form, person, place

from bible_ontology import nave_import, tipnr_import
from bible_ontology.nave import Patch
from bible_ontology.pins import load_pins

NAVE_FILE = "NavesTopicalDictionary.csv"


def counts(converted) -> dict[str, str]:
    return {i.reason: i.text for i in converted.skipped if i.line is None and i.tag is None}


def run(module, source, name, text):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / name
        path.write_text(text, encoding="utf-8", newline="")
        return module.convert({name: path}, load_pins()[source])


TIPNR_TEXT = tipnr_document(
    ["PERSON(s)", person("Zorin@Gen.1.1-Exo=H9001", tribe="Levi"), form(unique="Zorin@Gen.1.1-Exo", refs="Gen.1.1")],
    ["PLACE", place(), form(unique="Oreb@Gen.1.1", dstrong=None, translated="Oreb", refs="Gen.1.1; Gen.1.2")],
    ["PERSON(s)", person("Noref@Gen.2.1=H9003"), form(unique="Noref@Gen.2.1", refs="")],
)


class TipnrCountsTest(unittest.TestCase):
    def test_each_unit_adds_up_and_the_lines_reach_the_report(self):
        found = counts(run(tipnr_import, "tipnr", "tipnr.txt", TIPNR_TEXT))
        self.assertEqual(
            {k: v for k, v in found.items() if k.startswith("TIPNR")},
            {
                "TIPNR records read": "3",
                "TIPNR records written": "3",
                "TIPNR records left out": "0",
                "TIPNR name forms read": "3",
                "TIPNR name forms written": "2",
                "TIPNR name forms left out": "1",
                "TIPNR verse references read": "3",
                "TIPNR verse references written": "3",
                "TIPNR verse references left out": "0",
                "TIPNR tribe or nation values read": "1",
                "TIPNR tribe or nation values written": "1",
                "TIPNR tribe or nation values left out": "0",
                "TIPNR AI description fields read": "0",
                "TIPNR AI description fields written": "0",
                "TIPNR AI description fields left out": "0",
            },
        )

    def test_a_record_lost_without_a_line_stops_the_conversion(self):
        real = tipnr_import.add_names

        def lossy(parsed, source, kinds):
            problems = real(parsed, source, kinds)
            node = tipnr_import.entity_node(parsed.records[0])
            kinds["entity"].remove((node, tipnr_import.BO.sourceTag, None))
            return problems

        with mock.patch.object(tipnr_import, "add_names", lossy), self.assertRaises(ValueError):
            run(tipnr_import, "tipnr", "tipnr.txt", TIPNR_TEXT)


PATCH = Patch("ZORIN", "-A patched entry", (), "https://example.org/z", "2026-12-22")
NAVE_TEXT = nave_document(
    ("ZORIN", "-cut off"),
    ("AARON", lines("-A priest GEN 1:1; GEN 1:1", "-See MOSES", "-See MOSES")),
    ("MOSES", "-A prophet"),
    ("MOSES", lines("-A second row", "-Another line")),
)


class NaveCountsTest(unittest.TestCase):
    def converted(self, text=NAVE_TEXT):
        with mock.patch.object(nave_import, "read_patch", return_value=PATCH):
            return run(nave_import, "nave", NAVE_FILE, text)

    def test_each_unit_adds_up_and_what_was_merged_or_repeated_is_listed(self):
        converted = self.converted()
        found = counts(converted)
        self.assertEqual(
            int(found["Nave's lines read"]), int(found["Nave's lines written"]) + int(found["Nave's lines left out"])
        )
        self.assertEqual(found["Nave's lines left out: an earlier row has the same heading"], "3")
        self.assertEqual(found["Nave's references read"], "2")
        self.assertEqual(found["Nave's references written"], "1")
        self.assertEqual(found["Nave's references left out"], "1")
        reasons = {i.reason for i in converted.skipped if i.line is not None}
        self.assertIn("reference not imported: the same topic already has this passage", reasons)
        self.assertIn("pointer not imported: the same topic already points to this heading", reasons)

    def test_a_reference_lost_without_a_line_stops_the_conversion(self):
        real = nave_import.add_references

        def lossy(parsed, source, kinds):
            problems = real(parsed, source, kinds)
            problems.clear()
            return problems

        with mock.patch.object(nave_import, "add_references", lossy), self.assertRaises(ValueError):
            self.converted()


if __name__ == "__main__":
    unittest.main()
