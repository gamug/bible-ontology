"""TASK-125: verify_staging against a fake Hub client, on a tiny invented dataset (adr-036)."""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from test_manifest_retrieval import RANGES, RetrievalBase, pq, write_parquet

from bible_ontology import manifest, publish
from bible_ontology.publish import TOLERATED_FILES, verify_staging

TOKEN = "hf_SECRET_TOKEN_VALUE_123"


class FakeClient:
    """An in-memory branch store: {branch: {path: bytes}}. Holds a token like the real client, never shows it."""

    def __init__(self, files: dict[str, bytes], token: str = TOKEN, fail_on: str | None = None):
        self.branches = {"staging": dict(files), "main": {}}
        self._token = token
        self.fail_on = fail_on
        self.downloaded: list[Path] = []

    def list_files(self, branch):
        return sorted(self.branches[branch])

    def download(self, branch, path, dest):
        if path == self.fail_on:
            raise OSError(f"401 unauthorized, token {self._token}")
        dest = Path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(self.branches[branch][path])
        self.downloaded.append(dest)

    def upload(self, branch, path, data):
        self.branches[branch][path] = data

    def merge(self, source, target):
        self.branches[target].update(self.branches[source])

    def commit_id(self, branch):
        return f"commit-{branch}"

    def merge_commit_of(self, staging_commit):
        return f"merge-{staging_commit}"


class PublishBase(RetrievalBase):
    def setUp(self):
        super().setUp()
        self.data = self.full()
        graph = {s["path"]: (self.build / s["path"]).read_bytes() for s in self.data["shards"]}
        retrieval = {f["path"]: (self.retrieval / f["path"]).read_bytes() for f in self.data["retrieval"]["files"]}
        self.graph = FakeClient(graph)
        self.retr = FakeClient(retrieval)

    def verify(self, **kw):
        return verify_staging(self.data, self.graph, self.retr, pins=self.pins, **kw)


class VerifyTest(PublishBase):
    def test_all_good(self):
        self.assertEqual(self.verify(), [])

    def test_missing_graph_file(self):
        del self.graph.branches["staging"]["alpha/name-0001.ttl"]
        lines = self.verify()
        self.assertEqual(len(lines), 1)
        self.assertIn("alpha/name-0001.ttl", lines[0])
        self.assertIn("missing", lines[0])

    def test_missing_retrieval_file(self):
        del self.retr.branches["staging"]["index.sqlite"]
        lines = self.verify()
        self.assertEqual(len(lines), 1)
        self.assertIn("index.sqlite", lines[0])

    def test_unlisted_file(self):
        self.graph.branches["staging"]["alpha/extra.ttl"] = b"x"
        lines = self.verify()
        self.assertEqual(len(lines), 1)
        self.assertIn("alpha/extra.ttl", lines[0])
        self.assertIn("not listed", lines[0])

    def test_tolerated_files(self):
        for name in TOLERATED_FILES:
            self.graph.branches["staging"][name] = b"tolerated"
            self.retr.branches["staging"][name] = b"tolerated"
        self.assertEqual(self.verify(), [])

    def test_unsafe_manifest_paths_are_refused(self):
        for bad in ("../x.ttl", "a/../x.ttl", "/abs.ttl", "C:/x.ttl", "C:x.ttl", "a\\b.ttl"):
            with self.subTest(path=bad):
                self.assertFalse(publish._safe(bad))
        self.assertTrue(publish._safe("alpha/name-0001.ttl"))

    def test_unlisted_name_with_a_line_break_stays_on_one_line(self):
        self.graph.branches["staging"]["alpha/x\ny.ttl"] = b"x"
        lines = self.verify()
        self.assertEqual(len(lines), 1)
        self.assertNotIn("\n", lines[0])

    def test_unlisted_file_in_the_retrieval_repository(self):
        self.retr.branches["staging"]["extra.parquet"] = b"x"
        lines = self.verify()
        self.assertEqual(len(lines), 1)
        self.assertIn("retrieval/extra.parquet", lines[0])
        self.assertIn("not listed", lines[0])

    def test_extra_retrieval_file_without_a_record_is_refused(self):
        del self.data["retrieval"]
        lines = self.verify()
        self.assertTrue(lines)
        self.assertTrue(all(line.startswith("retrieval/") for line in lines))

    def test_no_retrieval_client_skips_that_repository(self):
        del self.data["retrieval"]
        self.assertEqual(verify_staging(self.data, self.graph, None, pins=self.pins), [])

    def test_notes_of_the_check_are_handed_back(self):
        notes = []
        with mock.patch.object(manifest, "check", return_value=["pyarrow is missing: Parquet not checked"]):
            self.assertEqual(self.verify(notes=notes), [])
        self.assertEqual(notes, ["pyarrow is missing: Parquet not checked"])

    def test_bytes_mismatch(self):
        self.graph.branches["staging"]["alpha/name-0001.ttl"] += b"\n"
        lines = self.verify()
        self.assertEqual(len(lines), 1)
        self.assertIn("bytes", lines[0])

    def test_sha_mismatch_same_size(self):
        path = "alpha/name-0001.ttl"
        original = self.graph.branches["staging"][path]
        self.graph.branches["staging"][path] = bytes([original[0] ^ 1]) + original[1:]
        lines = self.verify()
        self.assertEqual(len(lines), 1)
        self.assertIn("SHA-256", lines[0])
        self.assertNotIn("bytes", lines[0])

    def test_retrieval_sha_mismatch(self):
        original = self.retr.branches["staging"]["index.sqlite"]
        self.retr.branches["staging"]["index.sqlite"] = bytes([original[0] ^ 1]) + original[1:]
        lines = self.verify()
        self.assertEqual(len(lines), 1)
        self.assertIn("index.sqlite", lines[0])

    def test_manifest_check_failure_propagates(self):
        self.data["totalTriples"] += 1
        lines = self.verify()
        self.assertEqual(len(lines), 1)
        self.assertIn("total", lines[0])

    def test_retrieval_record_failure_propagates(self):
        self.data["retrieval"]["dimension"] = 5
        lines = self.verify()
        self.assertEqual(len(lines), 1)
        self.assertIn("dimension", lines[0])

    def test_each_refusal_is_one_line(self):
        del self.graph.branches["staging"]["alpha/name-0001.ttl"]
        self.graph.branches["staging"]["alpha/extra.ttl"] = b"x"
        del self.retr.branches["staging"]["index.sqlite"]
        lines = self.verify()
        self.assertEqual(len(lines), 3)
        for line in lines:
            self.assertNotIn("\n", line)

    def test_temp_folder_removed(self):
        self.verify()
        self.assertTrue(self.graph.downloaded)
        for path in self.graph.downloaded + self.retr.downloaded:
            self.assertFalse(path.exists())

    def test_keep_dir_keeps_verified_files(self):
        with tempfile.TemporaryDirectory() as keep:
            self.assertEqual(self.verify(keep_dir=keep), [])
            self.assertTrue((Path(keep) / "graph" / "alpha" / "name-0001.ttl").is_file())
            self.assertTrue((Path(keep) / "retrieval" / "ranges.json").is_file())

    def test_token_never_in_output(self):
        self.graph.fail_on = "alpha/name-0001.ttl"
        lines = self.verify()
        self.assertEqual(len(lines), 1)
        self.assertIn("OSError", lines[0])
        self.assertNotIn(TOKEN, lines[0])

    def test_check_called_with_downloaded_folders(self):
        with mock.patch.object(manifest, "check", wraps=manifest.check) as check:
            self.verify()
        _, kwargs = check.call_args
        self.assertTrue(kwargs["retrieval"])
        self.assertEqual(kwargs["pins"], self.pins)


@unittest.skipIf(pq is None, "pyarrow is not installed")
class ParquetTest(PublishBase):
    def test_real_parquet(self):
        for name, rows in RANGES["rows"].items():
            write_parquet(self.retrieval / f"{name}.parquet", rows)
        self.data = self.full()
        self.retr = FakeClient(
            {f["path"]: (self.retrieval / f["path"]).read_bytes() for f in self.data["retrieval"]["files"]}
        )
        graph = {s["path"]: (self.build / s["path"]).read_bytes() for s in self.data["shards"]}
        self.graph = FakeClient(graph)
        with mock.patch.object(manifest, "_parquet", return_value=pq):
            self.assertEqual(self.verify(), [])


if __name__ == "__main__":
    unittest.main()
