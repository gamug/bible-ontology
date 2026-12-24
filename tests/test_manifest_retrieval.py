"""TASK-124: the retrieval record of the release manifest (adr-034, adr-035), on tiny invented files."""

import contextlib
import copy
import io
import json
import subprocess
import sys
import tempfile
import unittest
from hashlib import sha256
from pathlib import Path
from unittest import mock

from test_manifest_build import Base

from bible_ontology import manifest
from bible_ontology.manifest import ManifestError

try:
    import numpy as np
except ImportError:  # CI never installs the optional group
    np = None
try:
    import pyarrow as pa
    import pyarrow.parquet as pq
except ImportError:
    pa = pq = None

ROOT = Path(__file__).resolve().parents[1]
RANGES = {"dimension": 768, "model": "owner/model", "model_revision": "abc123", "rows": {"Topic": 2, "TBox": 3}}


def write_parquet(path: Path, rows: int, dimension: int = 768) -> None:
    values = pa.array([i % 100 for i in range(rows * dimension)], type=pa.int8())
    table = pa.table(
        {
            "id": pa.array([str(i) for i in range(rows)], type=pa.string()),
            "vector": pa.FixedSizeListArray.from_arrays(values, dimension),
        }
    )
    pq.write_table(table, path)


class RetrievalBase(Base):
    def setUp(self):
        super().setUp()
        self.retrieval = self.root / "retrieval"
        self.retrieval.mkdir()
        (self.retrieval / "ranges.json").write_text(json.dumps(RANGES), encoding="utf-8")
        (self.retrieval / "index.sqlite").write_bytes(b"sqlite-fake")
        for name in ("Topic", "TBox"):
            (self.retrieval / f"{name}.parquet").write_bytes(f"parquet-{name}".encode())
        patcher = mock.patch.object(manifest, "_parquet", return_value=None)
        patcher.start()
        self.addCleanup(patcher.stop)

    def record(self) -> dict:
        return manifest.retrieval_record(self.retrieval)

    def full(self) -> dict:
        return manifest.build_manifest(
            "v1", self.build, pins=self.pins, metadata=self.metadata, retrieval=self.retrieval
        )


class RecordTest(RetrievalBase):
    def test_record_fields(self):
        data = self.record()
        self.assertEqual(data["repository"], "gamug/bible-ontology-retrieval")
        self.assertEqual(data["model"], {"name": "owner/model", "revision": "abc123"})
        self.assertEqual(data["dimension"], 768)
        self.assertEqual(data["ranges"], "ranges.json")
        self.assertEqual(data["rows"], {"TBox": 3, "Topic": 2})
        paths = [f["path"] for f in data["files"]]
        self.assertEqual(paths, ["TBox.parquet", "Topic.parquet", "index.sqlite", "ranges.json"])
        topic = next(f for f in data["files"] if f["path"] == "Topic.parquet")
        self.assertEqual(topic["bytes"], len(b"parquet-Topic"))
        self.assertEqual(topic["sha256"], sha256(b"parquet-Topic").hexdigest())
        self.assertEqual(topic["rows"], 2)

    def test_empty_class_has_no_file_and_no_record(self):
        (self.retrieval / "TBox.parquet").unlink()
        (self.retrieval / "ranges.json").write_text(
            json.dumps({**RANGES, "rows": {"Topic": 2, "TBox": 0}}), encoding="utf-8"
        )
        data = self.record()
        self.assertEqual(data["rows"], {"Topic": 2})
        self.assertEqual([f["path"] for f in data["files"]], ["Topic.parquet", "index.sqlite", "ranges.json"])
        manifest.check_retrieval(data, self.retrieval)

    def test_missing_file_at_build(self):
        (self.retrieval / "index.sqlite").unlink()
        with self.assertRaisesRegex(ManifestError, "index.sqlite"):
            self.record()

    def test_missing_ranges_at_build(self):
        (self.retrieval / "ranges.json").unlink()
        with self.assertRaisesRegex(ManifestError, "ranges.json"):
            self.record()

    def test_manifest_has_key_only_when_asked(self):
        self.assertNotIn("retrieval", self.built())
        self.assertIn("retrieval", self.full())

    def test_deterministic(self):
        self.assertEqual(json.dumps(self.record(), sort_keys=True), json.dumps(self.record(), sort_keys=True))


class CheckTest(RetrievalBase):
    def test_good(self):
        data = self.record()
        notes = manifest.check_retrieval(data, self.retrieval)
        self.assertTrue(any("pyarrow" in n for n in notes))  # the row count was not verified, and it says so

    def test_structure_only_without_folder(self):
        self.assertEqual(manifest.check_retrieval(self.record(), None), [])

    def test_missing_file(self):
        data = self.record()
        (self.retrieval / "Topic.parquet").unlink()
        with self.assertRaisesRegex(ManifestError, "Topic.parquet"):
            manifest.check_retrieval(data, self.retrieval)

    def test_hash_mismatch(self):
        data = self.record()
        (self.retrieval / "index.sqlite").write_bytes(b"changed!!!!")
        with self.assertRaisesRegex(ManifestError, "hash"):
            manifest.check_retrieval(data, self.retrieval)

    def test_bytes_mismatch(self):
        data = self.record()
        data["files"][0]["bytes"] += 1
        with self.assertRaisesRegex(ManifestError, "bytes"):
            manifest.check_retrieval(data, self.retrieval)

    def test_wrong_repository(self):
        data = self.record()
        data["repository"] = "other/x"
        with self.assertRaisesRegex(ManifestError, "repository"):
            manifest.check_retrieval(data, self.retrieval)

    def test_missing_required_fields(self):
        for field in ("model", "dimension", "ranges", "files", "rows"):
            with self.subTest(field=field):
                data = self.record()
                del data[field]
                with self.assertRaises(ManifestError):
                    manifest.check_retrieval(data, self.retrieval)

    def test_rows_without_file_record(self):
        data = self.record()
        data["files"] = [f for f in data["files"] if f["path"] != "Topic.parquet"]
        with self.assertRaisesRegex(ManifestError, "Topic"):
            manifest.check_retrieval(data, self.retrieval)

    def test_zero_row_class_in_the_record_is_refused(self):
        data = self.record()
        data["rows"]["TBox"] = 0
        with self.assertRaisesRegex(ManifestError, "empty class"):
            manifest.check_retrieval(data, self.retrieval)

    def test_file_record_rows_must_equal_the_class_rows(self):
        data = self.record()
        data["rows"]["Topic"] += 1
        with self.assertRaisesRegex(ManifestError, "file record says"):
            manifest.check_retrieval(data, self.retrieval)

    def test_class_name_cannot_be_a_path(self):
        data = self.record()
        data["rows"]["../x"] = 1
        with self.assertRaisesRegex(ManifestError, "not a class name"):
            manifest.check_retrieval(data, self.retrieval)

    def test_ranges_file_that_is_not_an_object_is_refused(self):
        data = self.record()
        (self.retrieval / "ranges.json").write_text("[1, 2]", encoding="utf-8")
        for entry in data["files"]:
            if entry["path"] == "ranges.json":
                entry["bytes"] = (self.retrieval / "ranges.json").stat().st_size
                entry["sha256"] = _hash(self.retrieval / "ranges.json")
        with self.assertRaisesRegex(ManifestError, "JSON object"):
            manifest.check_retrieval(data, self.retrieval)

    def test_ranges_dimension_differs(self):
        data = self.record()
        data["dimension"] = 512
        with self.assertRaisesRegex(ManifestError, "dimension"):
            manifest.check_retrieval(data, self.retrieval)

    def test_check_runs_it(self):
        data = self.full()
        manifest.check(data, self.build, pins=self.pins, retrieval=self.retrieval)
        (self.retrieval / "index.sqlite").write_bytes(b"changed!!!!")
        with self.assertRaisesRegex(ManifestError, "hash"):
            manifest.check(data, self.build, pins=self.pins, retrieval=self.retrieval)

    def test_existing_manifest_without_record_still_passes(self):
        data = copy.deepcopy(self.built())
        self.assertNotIn("retrieval", data)
        manifest.check(data, self.build, pins=self.pins)


class WriteTest(RetrievalBase):
    def test_write_is_byte_identical_on_rerun(self):
        out = self.root / "out"
        kwargs = {"pins": self.pins, "metadata": self.metadata, "retrieval": self.retrieval}
        first = manifest.write_manifest("v1", self.build, out, **kwargs).read_bytes()
        second = manifest.write_manifest("v1", self.build, out, **kwargs).read_bytes()
        self.assertEqual(first, second)
        self.assertIn(b'"retrieval"', first)

    def test_write_prints_the_notes_of_skipped_checks(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            manifest.write_manifest(
                "v1", self.build, self.root / "out", pins=self.pins, metadata=self.metadata, retrieval=self.retrieval
            )
        self.assertIn("manifest: note: retrieval: pyarrow is not installed", err.getvalue())

    def test_cli_refuses_a_missing_folder(self):
        (self.root / "empty").mkdir()
        with tempfile.TemporaryDirectory() as tmp:
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "bible_ontology.manifest",
                    "--tag",
                    "v1",
                    "--build",
                    str(self.root / "empty"),
                    "--out",
                    tmp,
                    "--retrieval",
                    str(self.root / "nope"),
                ],
                check=False,
                capture_output=True,
                text=True,
                cwd=ROOT,
            )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("retrieval", result.stderr)


@unittest.skipIf(pq is None, "pyarrow is in the optional group; install it to run this test")
class ParquetCheckTest(RetrievalBase):
    def setUp(self):
        super().setUp()
        mock.patch.stopall()
        write_parquet(self.retrieval / "Topic.parquet", 2)
        write_parquet(self.retrieval / "TBox.parquet", 3)

    def test_good_has_no_note(self):
        self.assertEqual(manifest.check_retrieval(self.record(), self.retrieval), [])

    def test_row_count_mismatch(self):
        data = self.record()
        write_parquet(self.retrieval / "Topic.parquet", 5)
        data["files"] = [
            {**f, "bytes": (self.retrieval / f["path"]).stat().st_size, "sha256": _hash(self.retrieval / f["path"])}
            if f["path"] == "Topic.parquet"
            else f
            for f in data["files"]
        ]
        with self.assertRaisesRegex(ManifestError, "rows"):
            manifest.check_retrieval(data, self.retrieval)

    def test_vector_type_other_than_int8_is_refused(self):
        values = pa.array([0.5] * (2 * 768), type=pa.float32())
        table = pa.table({"vector": pa.FixedSizeListArray.from_arrays(values, 768)})
        pq.write_table(table, self.retrieval / "Topic.parquet")
        with self.assertRaisesRegex(ManifestError, "int8"):
            manifest.check_retrieval(self.record(), self.retrieval)

    def test_dimension_differs_in_file(self):
        write_parquet(self.retrieval / "Topic.parquet", 2, dimension=64)
        data = self.record()
        with self.assertRaisesRegex(ManifestError, "dimension"):
            manifest.check_retrieval(data, self.retrieval)


def _hash(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


if __name__ == "__main__":
    unittest.main()
