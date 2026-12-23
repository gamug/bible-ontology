"""TASK-114: build and check the release manifest (adr-034), on invented build folders."""

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_manifest_sources import fixture, pins_of

from bible_ontology import manifest
from bible_ontology.manifest import ManifestError

ROOT = Path(__file__).resolve().parents[1]
PREFIX = "@prefix ex: <http://example.org/> .\n"
METADATA = """
[dataset]
id = "owner/dataset"

[advice]
source = "adr-014"
text = "Read the licences."

[numbering]
alpha = "not stated"
beta = "not stated"
"""


def turtle(count: int) -> str:
    return PREFIX + "".join(f"ex:s{i} ex:p ex:o{i} .\n" for i in range(count))


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.build = self.root / "build"
        self.build.mkdir()
        self.metadata = self.root / "metadata.toml"
        self.metadata.write_text(METADATA, encoding="utf-8")
        self.pins = pins_of(fixture("alpha", "beta"))
        for source, name, count in [
            ("alpha", "name-0001.ttl", 2),
            ("alpha", "name-0002.ttl", 3),
            ("beta", "x-0001.ttl", 4),
        ]:
            folder = self.build / source
            folder.mkdir(exist_ok=True)
            (folder / name).write_text(turtle(count), encoding="utf-8")
            (self.build / f"{source}.done").write_text("x", encoding="utf-8")

    def built(self) -> dict:
        return manifest.build_manifest("v1", self.build, pins=self.pins, metadata=self.metadata)


class BuildTest(Base):
    def test_counts_are_sums(self):
        data = self.built()
        by_key = {s["key"]: s["triples"] for s in data["sources"]}
        self.assertEqual(by_key, {"alpha": 5, "beta": 4})
        self.assertEqual(data["totalTriples"], 9)
        self.assertEqual(len(data["shards"]), 3)

    def test_parts_present_and_revision_null(self):
        data = self.built()
        self.assertIn("datasetRevision", data)
        self.assertIsNone(data["datasetRevision"])
        self.assertEqual(data["datasetId"], "owner/dataset")
        self.assertEqual(data["tag"], "v1")
        for key in ("consumerAdvice", "numbering", "risks"):
            self.assertIn(key, data)

    def test_source_without_shards_counts_zero(self):
        (self.build / "beta" / "x-0001.ttl").unlink()
        (self.build / "beta").rmdir()
        (self.build / "beta.done").unlink()
        data = self.built()
        self.assertEqual({s["key"]: s["triples"] for s in data["sources"]}["beta"], 0)

    def test_check_accepts_built(self):
        manifest.check(self.built(), self.build, pins=self.pins)

    def refuse(self, change, pattern=""):
        data = self.built()
        change(data)
        with self.assertRaisesRegex(ManifestError, pattern):
            manifest.check(data, self.build, pins=self.pins)

    def test_refuses_missing_source(self):
        self.refuse(lambda d: d["sources"].pop(0), pattern="alpha")

    def test_refuses_missing_licence(self):
        self.refuse(lambda d: d["sources"][0].update(licence=""), pattern="licence")

    def test_refuses_missing_attribution(self):
        self.refuse(lambda d: d["sources"][1].pop("attribution"), pattern="attribution")

    def test_refuses_hash_mismatch(self):
        self.refuse(lambda d: d["shards"][0].update(sha256="0" * 64), pattern="hash")

    def test_refuses_changed_file(self):
        data = self.built()
        (self.build / "alpha" / "name-0001.ttl").write_text(turtle(9), encoding="utf-8")
        with self.assertRaisesRegex(ManifestError, "hash"):
            manifest.check(data, self.build, pins=self.pins)

    def test_without_build_hashes_are_not_compared(self):
        data = self.built()
        data["shards"][0]["sha256"] = "0" * 64
        manifest.check(data, None, pins=self.pins)

    def test_refuses_source_count_not_sum(self):
        self.refuse(lambda d: d["sources"][0].update(triples=99), pattern="alpha")

    def test_refuses_shard_without_count(self):
        self.refuse(lambda d: d["shards"][0].pop("triples"), pattern="triple count")

    def test_a_source_with_no_shard_passes_with_zero(self):
        data = self.built()
        data["shards"] = [s for s in data["shards"] if not s["path"].startswith("beta/")]
        data["sources"][1]["triples"] = 0
        data["totalTriples"] = sum(s["triples"] for s in data["shards"])
        manifest.check(data, None, pins=self.pins)

    def test_refuses_total_not_sum(self):
        self.refuse(lambda d: d.update(totalTriples=1), pattern="total")

    def test_refuses_missing_revision_key(self):
        self.refuse(lambda d: d.pop("datasetRevision"), pattern="datasetRevision")

    def test_null_revision_is_allowed(self):
        data = self.built()
        data["datasetRevision"] = None
        manifest.check(data, self.build, pins=self.pins)

    def test_check_does_not_mutate(self):
        data = self.built()
        before = copy.deepcopy(data)
        manifest.check(data, self.build, pins=self.pins)
        self.assertEqual(data, before)


class WriteTest(Base):
    def write(self, tag="v1", out=None):
        out = out or self.root / "out"
        return manifest.write_manifest(tag, self.build, out, pins=self.pins, metadata=self.metadata)

    def test_rerun_is_byte_identical(self):
        path = self.write()
        first = path.read_bytes()
        self.assertEqual(self.write().read_bytes(), first)
        self.assertEqual(path, self.root / "out" / "v1.json")
        self.assertTrue(first.endswith(b"\n"))
        text = first.decode()
        data = json.loads(text)
        self.assertEqual(text, json.dumps(data, indent=1, sort_keys=True, ensure_ascii=False) + "\n")
        self.assertEqual(list(path.parent.iterdir()), [path])

    def test_failed_check_leaves_no_file(self):
        (self.build / "beta.done").unlink()
        with self.assertRaises(ManifestError):
            self.write()
        out = self.root / "out"
        self.assertEqual(list(out.iterdir()) if out.exists() else [], [])

    def test_bad_tags(self):
        for tag in ["", "../x", "a/b", "a\\b", ".hidden", "a b", "é", "v1.json/", "a:b", "v1."]:
            with self.subTest(tag=tag), self.assertRaises(ManifestError):
                self.write(tag)
        self.assertFalse((self.root / "out").exists())

    def test_good_tags(self):
        for tag in ["v1", "2026-12-23", "r1.2_x"]:
            with self.subTest(tag=tag):
                self.assertTrue(self.write(tag).is_file())

    def test_cli(self):
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "bible_ontology.manifest",
                "--tag",
                "../x",
                "--build",
                str(self.build),
                "--out",
                str(self.root / "o"),
            ],
            check=False,
            capture_output=True,
            text=True,
            cwd=ROOT,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("tag", result.stderr)
        self.assertFalse((self.root / "o").exists())


class CommittedTest(unittest.TestCase):
    def test_every_committed_manifest_passes_check(self):
        for path in sorted((ROOT / "releases").glob("*.json")):
            with self.subTest(path=path.name):
                manifest.check(json.loads(path.read_text(encoding="utf-8")))


if __name__ == "__main__":
    unittest.main()
