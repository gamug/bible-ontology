"""TASK-112: the shard records of the release manifest (adr-034), on an invented build folder."""

import json
import tempfile
import unittest
from hashlib import sha256
from pathlib import Path
from unittest import mock

from bible_ontology import manifest
from bible_ontology.manifest import ManifestError, shard_records

KEYS = ["alpha", "name-match-ai", "place-match-ai", "tipnr"]
PREFIX = "@prefix ex: <http://example.org/> .\n"


def turtle(count: int, tag: str = "a") -> str:
    return PREFIX + "".join(f"ex:{tag}{i} ex:p ex:o{i} .\n" for i in range(count))


class ShardRecordsTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.build = Path(self._tmp.name)

    def shard(self, source: str, name: str, count: int, tag: str = "a", done: bool = True) -> Path:
        folder = self.build / source
        folder.mkdir(exist_ok=True)
        path = folder / name
        path.write_text(turtle(count, tag), encoding="utf-8")
        if done:
            (self.build / f"{source}.done").write_text("x", encoding="utf-8")
        return path

    def records(self):
        return shard_records(self.build, KEYS)

    def test_fields_and_sorting(self):
        path = self.shard("tipnr", "name-0001.ttl", 3)
        self.shard("alpha", "claim-0002.ttl", 2)
        self.shard("alpha", "claim-0001.ttl", 1)
        records = self.records()
        self.assertEqual(
            [r["path"] for r in records], ["alpha/claim-0001.ttl", "alpha/claim-0002.ttl", "tipnr/name-0001.ttl"]
        )
        last = records[-1]
        self.assertEqual(set(last), {"path", "bytes", "sha256", "triples", "aiWritten"})
        self.assertEqual(last["bytes"], path.stat().st_size)
        self.assertEqual(last["sha256"], sha256(path.read_bytes()).hexdigest())
        self.assertEqual([r["triples"] for r in records], [1, 2, 3])

    def test_sorted_by_path_not_by_folder_name(self):
        self.shard("alpha", "claim-0001.ttl", 1)
        self.shard("alpha-x", "claim-0001.ttl", 1)
        records = shard_records(self.build, ["alpha", "alpha-x"])
        self.assertEqual([r["path"] for r in records], ["alpha-x/claim-0001.ttl", "alpha/claim-0001.ttl"])

    def test_a_ttl_file_that_is_not_a_shard_is_ignored(self):
        self.shard("alpha", "claim-0001.ttl", 1)
        (self.build / "alpha" / "notes.ttl").write_text("not turtle at all {", encoding="utf-8")
        self.assertEqual([r["path"] for r in self.records()], ["alpha/claim-0001.ttl"])

    def test_ai_written_marks(self):
        self.shard("tipnr", "description-0001.ttl", 1)
        self.shard("tipnr", "name-0001.ttl", 1)
        self.shard("name-match-ai", "claim-0001.ttl", 1)
        self.shard("place-match-ai", "anything-0001.ttl", 1)
        self.shard("alpha", "description-0001.ttl", 1)
        marks = {r["path"]: r["aiWritten"] for r in self.records()}
        self.assertEqual(
            marks,
            {
                "alpha/description-0001.ttl": False,
                "name-match-ai/claim-0001.ttl": True,
                "place-match-ai/anything-0001.ttl": True,
                "tipnr/description-0001.ttl": True,
                "tipnr/name-0001.ttl": False,
            },
        )

    def test_missing_done_stops_naming_the_folder(self):
        self.shard("alpha", "claim-0001.ttl", 1, done=False)
        with self.assertRaisesRegex(ManifestError, "alpha"):
            self.records()

    def test_unknown_source_stops_naming_the_folder(self):
        self.shard("mystery", "claim-0001.ttl", 1)
        with self.assertRaisesRegex(ManifestError, "mystery"):
            self.records()

    def test_work_folders_and_sidecars_are_ignored(self):
        self.shard("alpha", "claim-0001.ttl", 1)
        (self.build / "stray.work").mkdir()
        (self.build / "stray.work" / "x-0001.ttl").write_text(turtle(1), encoding="utf-8")
        (self.build / "stray.triples.json").write_text("{}", encoding="utf-8")
        self.assertEqual([r["path"] for r in self.records()], ["alpha/claim-0001.ttl"])

    def test_sidecar_skips_parsing_on_the_second_run(self):
        self.shard("alpha", "claim-0001.ttl", 2)
        first = self.records()
        sidecar = self.build / "alpha.triples.json"
        entry = json.loads(sidecar.read_text(encoding="utf-8"))["claim-0001.ttl"]
        self.assertEqual(set(entry), {"sha256", "rdflib", "triples"})
        self.assertEqual(entry["triples"], 2)
        with mock.patch.object(manifest, "_count_triples", side_effect=AssertionError("parsed")) as parse:
            second = self.records()
        parse.assert_not_called()
        self.assertEqual(first, second)

    def test_changed_shard_is_parsed_again(self):
        path = self.shard("alpha", "claim-0001.ttl", 2)
        self.records()
        path.write_text(turtle(5), encoding="utf-8")
        with mock.patch.object(manifest, "_count_triples", wraps=manifest._count_triples) as parse:
            records = self.records()
        self.assertEqual(parse.call_count, 1)
        self.assertEqual(records[0]["triples"], 5)

    def test_other_rdflib_version_is_parsed_again(self):
        self.shard("alpha", "claim-0001.ttl", 2)
        self.records()
        with (
            mock.patch.object(manifest.rdflib, "__version__", "0.0.0"),
            mock.patch.object(manifest, "_count_triples", wraps=manifest._count_triples) as parse,
        ):
            self.records()
        self.assertEqual(parse.call_count, 1)

    def test_sidecar_and_version_stay_out_of_the_records(self):
        self.shard("alpha", "claim-0001.ttl", 2)
        text = json.dumps(self.records())
        self.assertNotIn("rdflib", text)
        self.assertNotIn("triples.json", text)

    def test_rerun_is_identical_and_leaves_the_sidecar_bytes(self):
        self.shard("alpha", "claim-0001.ttl", 2)
        self.shard("tipnr", "description-0001.ttl", 1)
        first = self.records()
        before = (self.build / "alpha.triples.json").read_bytes()
        self.assertEqual(self.records(), first)
        self.assertEqual((self.build / "alpha.triples.json").read_bytes(), before)
        self.assertEqual(list(self.build.glob("*.tmp")), [])

    def test_invalid_turtle_stops_naming_the_file(self):
        path = self.shard("alpha", "claim-0001.ttl", 1)
        path.write_text("this is not turtle {", encoding="utf-8")
        with self.assertRaisesRegex(ManifestError, "alpha/claim-0001.ttl"):
            self.records()

    def test_a_stopped_run_keeps_the_counts_of_the_shards_it_did_not_reach(self):
        self.shard("alpha", "claim-0001.ttl", 1)
        self.shard("alpha", "claim-0002.ttl", 2)
        self.records()
        saved = json.loads((self.build / "alpha.triples.json").read_text(encoding="utf-8"))
        (self.build / "alpha" / "claim-0001.ttl").write_text("this is not turtle {", encoding="utf-8")
        with self.assertRaises(ManifestError):
            self.records()
        after = json.loads((self.build / "alpha.triples.json").read_text(encoding="utf-8"))
        self.assertEqual(after["claim-0002.ttl"], saved["claim-0002.ttl"])
        (self.build / "alpha" / "claim-0002.ttl").unlink()
        (self.build / "alpha" / "claim-0001.ttl").write_text(turtle(1), encoding="utf-8")
        self.records()
        final = json.loads((self.build / "alpha.triples.json").read_text(encoding="utf-8"))
        self.assertEqual(set(final), {"claim-0001.ttl"})


if __name__ == "__main__":
    unittest.main()
