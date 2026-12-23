"""TASK-090: one table says what every shape fixture must report (adr-027)."""

import unittest

from shacl_helper import FIXTURES

from bible_ontology.fixture_cases import CASES

# Cases in the table: the six test modules held 363 before it moved (adr-027); edges gained 10 (adr-028) and 27 (adr-030).
HELD = {"core": 41, "edges": 114, "entities": 102, "passage": 71, "provenance": 29, "topics": 43}


class FixtureCasesTest(unittest.TestCase):
    def test_the_table_holds_every_case_the_modules_held(self):
        self.assertEqual({name: len(cases) for name, cases in CASES.items()}, HELD)

    def test_every_fixture_file_has_an_entry_and_every_entry_has_a_file(self):
        for name, cases in CASES.items():
            with self.subTest(shapes=name):
                files = {path.stem for path in (FIXTURES / name).glob("*.ttl")} - {"base"}
                self.assertEqual(files, set(cases))


if __name__ == "__main__":
    unittest.main()
