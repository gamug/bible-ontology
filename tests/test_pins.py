"""TASK-042: the pin file names every input with its version, hash, licence and attribution."""

import re
import tempfile
import unittest
from pathlib import Path

from bible_ontology.pins import PinError, load_pins

GOOD = """
[sources.demo]
name = "Demo"
version = "1"
licence = "CC BY 4.0"
attribution = "Demo authors"
source_url = "https://example.org/demo"
change_note = "Converted to Turtle."

[[sources.demo.files]]
name = "demo.txt"
url = "https://example.org/demo.txt"
sha256 = "%s"
""" % ("a" * 64)


def load(text: str):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "sources.toml"
        path.write_text(text, encoding="utf-8")
        return load_pins(path)


class LoaderTest(unittest.TestCase):
    def test_a_source_and_its_files(self):
        source = load(GOOD)["demo"]
        self.assertEqual((source.id, source.name, source.version), ("demo", "Demo", "1"))
        self.assertEqual((source.licence, source.attribution), ("CC BY 4.0", "Demo authors"))
        self.assertEqual([(f.name, f.sha256) for f in source.files], [("demo.txt", "a" * 64)])

    def test_a_faulty_pin_is_an_error(self):
        file_block = GOOD[GOOD.index("[[sources.demo.files]]") :]
        for label, text in {
            "missing field": GOOD.replace('attribution = "Demo authors"\n', ""),
            "blank field": GOOD.replace('"Demo authors"', '"  "'),
            "number": GOOD.replace('version = "1"', "version = 1"),
            "unknown field": GOOD.replace('name = "Demo"', 'name = "Demo"\nextra = "x"'),
            "short hash": GOOD.replace("a" * 64, "a" * 63),
            "upper hash": GOOD.replace("a" * 64, "A" * 64),
            "plain http": GOOD.replace("https://example.org/demo.txt", "http://example.org/demo.txt"),
            "path in name": GOOD.replace('name = "demo.txt"', 'name = "../demo.txt"'),
            "folder name": GOOD.replace('name = "demo.txt"', 'name = ".."'),
            "path in id": GOOD.replace("sources.demo", 'sources."../x"'),
            "same file twice": GOOD + file_block,
            "no files": GOOD[: GOOD.index("[[sources.demo.files]]")],
            "nothing": "",
            "not toml": "[sources",
            "sources is a value": "sources = 1",
            "source is a value": "[sources]\ndemo = 1",
            "files is a value": GOOD[: GOOD.index("[[sources.demo.files]]")] + "files = 1",
            "file is a value": GOOD[: GOOD.index("[[sources.demo.files]]")] + "files = [1]",
            "stray table": GOOD + "[other]\n",
        }.items():
            with self.subTest(label), self.assertRaises(PinError):
                load(text)


DERIVED_FROM = {
    "name-match": ("tipnr", "nave"),
    "name-match-ai": ("tipnr", "nave"),
    "place-match": ("tipnr", "geocoding"),
    "place-match-ai": ("tipnr", "geocoding"),
}
DERIVED = tuple(DERIVED_FROM)


class CommittedPinsTest(unittest.TestCase):
    def test_the_inputs(self):
        pins = load_pins()
        self.assertEqual(
            {source: [f.name for f in pin.files] for source, pin in pins.items()},
            {
                "tipnr": ["tipnr.txt"],
                "tvtms": ["tvtms.txt"],
                "nave": ["NavesTopicalDictionary.csv"],
                "cross-references": ["cross-references.zip"],
                "topic-scores": ["topic-scores.zip"],
                "geocoding": ["ancient.jsonl", "modern.jsonl", "source.jsonl"],
                "name-match": ["tipnr.txt", "NavesTopicalDictionary.csv"],
                "name-match-ai": ["tipnr.txt", "NavesTopicalDictionary.csv"],
                "place-match": ["tipnr.txt", "ancient.jsonl", "modern.jsonl", "source.jsonl"],
                "place-match-ai": ["tipnr.txt", "ancient.jsonl", "modern.jsonl", "source.jsonl"],
            },
        )

    def test_repository_files_are_fetched_at_the_pinned_commit(self):
        for source, pin in load_pins().items():
            if source in DERIVED:
                continue  # its files are those of the sources it is derived from, checked below
            for file in pin.files:
                with self.subTest(source=source, file=file.name):
                    self.assertTrue(file.url.startswith("https://"))
                    if "raw.githubusercontent.com" in file.url:
                        self.assertRegex(pin.version, re.compile(r"^[0-9a-f]{40}$"))
                        self.assertIn(f"/{pin.version}/", file.url)

    def test_the_derived_source_repeats_the_pins_it_is_derived_from(self):
        pins = load_pins()
        for name, origin_names in DERIVED_FROM.items():
            origins = [pins[origin] for origin in origin_names]
            derived = pins[name]
            self.assertEqual(
                sorted(derived.files, key=lambda f: f.name),
                sorted((f for origin in origins for f in origin.files), key=lambda f: f.name),
            )
            for origin in origins:
                self.assertIn(origin.version, derived.version)
                self.assertIn(origin.attribution, derived.attribution)
                self.assertEqual(origin.licence, derived.licence)


if __name__ == "__main__":
    unittest.main()
