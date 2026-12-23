"""TASK-113: the accepted risks, the consumer advice and the dataset revision of the manifest (adr-034)."""

import tempfile
import unittest
from pathlib import Path

from bible_ontology.manifest import (
    DATASET_REVISION,
    ManifestError,
    dataset_metadata,
    revision_is_unset,
    risk_records,
)
from bible_ontology.pins import load_pins

KEYS = ["alpha", "beta"]
GOOD = """
[dataset]
id = "owner/demo"

[advice]
source = "adr-013"
text = "Show AI-written descriptions only when labelled."

[numbering]
alpha = "English (KJV)"
beta = "not stated"

[[risks]]
id = "R1"
source = "alpha"
origin = "adr-014"
text = "A risk."

[[risks]]
id = "R2"
source = "all"
origin = "RSK-002"
text = "Another risk."
"""


def write(text: str) -> Path:
    folder = tempfile.mkdtemp()
    path = Path(folder) / "metadata.toml"
    path.write_text(text, encoding="utf-8")
    return path


class RiskRecordsTest(unittest.TestCase):
    def test_records_use_camel_case_keys(self):
        records = risk_records(write(GOOD), KEYS)
        self.assertEqual(
            records[0],
            {"id": "R1", "source": "alpha", "origin": "adr-014", "text": "A risk."},
        )
        self.assertEqual([r["source"] for r in records], ["alpha", "all"])

    def test_a_risk_without_a_source_stops_the_run(self):
        bad = GOOD.replace('source = "alpha"\n', "")
        with self.assertRaisesRegex(ManifestError, "R1"):
            risk_records(write(bad), KEYS)

    def test_a_risk_without_text_stops_the_run(self):
        bad = GOOD.replace('text = "A risk."', 'text = " "')
        with self.assertRaisesRegex(ManifestError, "R1"):
            risk_records(write(bad), KEYS)

    def test_a_risk_with_an_unknown_source_stops_the_run(self):
        bad = GOOD.replace('source = "alpha"', 'source = "gamma"')
        with self.assertRaisesRegex(ManifestError, "R1.*gamma"):
            risk_records(write(bad), KEYS)

    def test_a_missing_file_stops_the_run(self):
        with self.assertRaises(ManifestError):
            risk_records(Path(tempfile.mkdtemp()) / "none.toml", KEYS)


class DatasetMetadataTest(unittest.TestCase):
    def test_the_shape_task_114_joins(self):
        meta = dataset_metadata(write(GOOD), KEYS)
        self.assertEqual(meta["datasetId"], "owner/demo")
        self.assertEqual(
            meta["consumerAdvice"], {"source": "adr-013", "text": "Show AI-written descriptions only when labelled."}
        )
        self.assertEqual(meta["numbering"], {"alpha": "English (KJV)", "beta": "not stated"})

    def test_a_source_without_a_numbering_note_stops_the_run(self):
        bad = GOOD.replace('beta = "not stated"\n', "")
        with self.assertRaisesRegex(ManifestError, "beta"):
            dataset_metadata(write(bad), KEYS)

    def test_a_missing_dataset_id_stops_the_run(self):
        with self.assertRaisesRegex(ManifestError, "dataset"):
            dataset_metadata(write(GOOD.replace('id = "owner/demo"', "")), KEYS)

    def test_the_revision_is_unset(self):
        self.assertIsNone(DATASET_REVISION)


class RevisionTest(unittest.TestCase):
    def test_revision_is_unset_only_for_null(self):
        self.assertIsNone(DATASET_REVISION)
        self.assertTrue(revision_is_unset({"datasetRevision": None}))
        self.assertFalse(revision_is_unset({"datasetRevision": "abc123"}))

    def test_a_missing_key_counts_as_unset(self):
        self.assertTrue(revision_is_unset({}))


class UnknownNumberingTest(unittest.TestCase):
    def test_numbering_for_a_key_not_in_sources_toml_stops_the_run(self):
        bad = GOOD.replace('beta = "not stated"', 'beta = "not stated"\ngamma = "x"')
        with self.assertRaisesRegex(ManifestError, "gamma"):
            dataset_metadata(write(bad), KEYS)


class NumberingTextTest(unittest.TestCase):
    def test_a_blank_numbering_note_stops_the_run(self):
        bad = GOOD.replace('beta = "not stated"', 'beta = "  "')
        with self.assertRaisesRegex(ManifestError, "beta"):
            dataset_metadata(write(bad), KEYS)

    def test_surrounding_whitespace_is_stripped(self):
        padded = GOOD.replace('beta = "not stated"', 'beta = "  not stated  "')
        self.assertEqual(dataset_metadata(write(padded), KEYS)["numbering"]["beta"], "not stated")


class DuplicateRiskTest(unittest.TestCase):
    def test_a_risk_id_used_twice_stops_the_run(self):
        doubled = GOOD + GOOD[GOOD.index("[[risks]]") :]
        with self.assertRaisesRegex(ManifestError, "R1"):
            risk_records(write(doubled), KEYS)


class RealMetadataTest(unittest.TestCase):
    def test_the_real_file_parses_and_matches_sources_toml(self):
        keys = set(load_pins())
        records = risk_records()
        self.assertTrue(records)
        for record in records:
            self.assertTrue(record["source"] == "all" or record["source"] in keys, record)
        meta = dataset_metadata()
        self.assertEqual(meta["datasetId"], "gamug/bible-ontology-graph")
        self.assertEqual(set(meta["numbering"]), keys)
        self.assertIn("labelled", meta["consumerAdvice"]["text"])


if __name__ == "__main__":
    unittest.main()
