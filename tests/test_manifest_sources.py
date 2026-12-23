"""TASK-111: the source records of the release manifest (adr-034)."""

import tempfile
import unittest
from pathlib import Path

from bible_ontology.manifest import source_records
from bible_ontology.pins import PinError, load_pins

SOURCE = """
[sources.{key}]
name = "{key} name"
version = "1"
licence = "CC BY 4.0"
attribution = "{key} authors"
source_url = "https://example.org/{key}"
change_note = "Converted to Turtle."

[[sources.{key}.files]]
name = "{key}-b.txt"
url = "https://example.org/{key}-b.txt"
sha256 = "{b}"

[[sources.{key}.files]]
name = "{key}-a.txt"
url = "https://example.org/{key}-a.txt"
sha256 = "{a}"
"""


def pins_of(text: str):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "sources.toml"
        path.write_text(text, encoding="utf-8")
        return load_pins(path)


def fixture(*keys: str) -> str:
    return "".join(SOURCE.format(key=key, a="a" * 64, b="b" * 64) for key in keys)


class SourceRecordsTest(unittest.TestCase):
    def test_one_record_per_source_sorted_by_key(self):
        records = source_records(pins_of(fixture("zeta", "alpha")))
        self.assertEqual([r["key"] for r in records], ["alpha", "zeta"])

    def test_the_record_fields(self):
        record = source_records(pins_of(fixture("demo")))[0]
        self.assertEqual(
            record,
            {
                "key": "demo",
                "name": "demo name",
                "version": "1",
                "licence": "CC BY 4.0",
                "attribution": "demo authors",
                "sourceUrl": "https://example.org/demo",
                "changeNote": "Converted to Turtle.",
                "files": [
                    {"name": "demo-b.txt", "sha256": "b" * 64},
                    {"name": "demo-a.txt", "sha256": "a" * 64},
                ],
            },
        )

    def test_the_record_holds_no_file_content_or_file_url(self):
        record = source_records(pins_of(fixture("demo")))[0]
        for file in record["files"]:
            self.assertEqual(set(file), {"name", "sha256"})

    def test_no_licence_or_attribution_is_refused_with_the_key(self):
        # pins.py refuses these first and names the key, so no Source without them reaches source_records.
        for field in ("licence", "attribution"):
            text = fixture("good") + fixture("bad").replace(f"{field} = ", f"x{field} = ")
            with self.assertRaisesRegex(PinError, "bad"):
                source_records(pins_of(text))
            blank = fixture("bad").replace('"CC BY 4.0"', '""').replace('"bad authors"', '""')
            with self.assertRaisesRegex(PinError, "bad"):
                source_records(pins_of(blank))


class RealPinsTest(unittest.TestCase):
    def test_every_real_source_has_a_record(self):
        pins = load_pins()
        self.assertEqual([r["key"] for r in source_records(pins)], sorted(pins))
        self.assertEqual(len(pins), 10)
