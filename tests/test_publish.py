"""TASK-125: verify_staging against a fake Hub client, on a tiny invented dataset (adr-036)."""

import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from test_manifest_retrieval import RANGES, RetrievalBase, pq, write_parquet

from bible_ontology import manifest, publish
from bible_ontology.publish import TOLERATED_FILES, verify_staging

TOKEN = "hf_SECRET_TOKEN_VALUE_123"


class FakeClient:
    """An in-memory branch store: {branch: {path: bytes}}. Holds a token like the real client, never shows it."""

    def __init__(self, files: dict[str, bytes], token: str = TOKEN, fail_on: str | None = None, name: str = ""):
        self.name = name
        self.branches = {"staging": dict(files), "main": {}}
        self.staging_commits = 0
        self.main_commits = 0
        self.merged: dict[str, str] = {}  # staging head -> main commit
        self.merges = 0
        self.uploads: list[tuple[str, str]] = []
        self.fail_upload = False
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
        if self.fail_upload:
            raise OSError(f"network down, token {self._token}")
        self.branches[branch][path] = data
        self.uploads.append((branch, path))
        self._bump(branch)

    def _bump(self, branch):
        if branch == "main":
            self.main_commits += 1
        else:
            self.staging_commits += 1

    def merge(self, source, target):
        self.merges += 1
        head = self.commit_id(source)
        self.branches[target].update(self.branches[source])
        self._bump(target)
        self.merged[head] = self.commit_id(target)

    def commit_id(self, branch):
        return f"{self.name}{branch}-{self.main_commits if branch == 'main' else self.staging_commits}"

    def merge_commit_of(self, staging_commit):
        return self.merged.get(staging_commit, "")


class PublishBase(RetrievalBase):
    def setUp(self):
        super().setUp()
        self.data = self.full()
        graph = {s["path"]: (self.build / s["path"]).read_bytes() for s in self.data["shards"]}
        retrieval = {f["path"]: (self.retrieval / f["path"]).read_bytes() for f in self.data["retrieval"]["files"]}
        self.graph = FakeClient(graph, name="g-")
        self.retr = FakeClient(retrieval, name="r-")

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


class HuggingFaceMergeTest(unittest.TestCase):
    """`HuggingFaceClient.merge` over a mocked API and a stand-in `huggingface_hub`; never touches the Hub."""

    def setUp(self):
        fake = types.ModuleType("huggingface_hub")
        fake.CommitOperationAdd = lambda **kw: ("add", kw["path_in_repo"])
        fake.CommitOperationDelete = lambda **kw: ("delete", kw["path_in_repo"])
        patcher = mock.patch.dict(sys.modules, {"huggingface_hub": fake})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.client = object.__new__(publish.HuggingFaceClient)
        self.client.repository = "owner/name"
        self.client._api = mock.Mock()
        self.client._api.repo_info.return_value.sha = "abc123"
        self.files = {
            "staging": ["a/one.ttl", "manifest.json"],
            "main": ["README.md", ".gitattributes", "manifest.json", "old/gone.ttl", "a/one.ttl"],
        }
        mock.patch.object(self.client, "list_files", side_effect=lambda branch: self.files[branch]).start()
        mock.patch.object(self.client, "download").start()
        self.addCleanup(mock.patch.stopall)

    def test_merge_adds_staged_files_and_deletes_only_main_only_files(self):
        self.client.merge("staging", "main")
        (call,) = self.client._api.create_commit.call_args_list
        self.assertEqual(sorted(call.args[1]), [("add", "a/one.ttl"), ("delete", "old/gone.ttl")])
        self.assertEqual(call.kwargs["commit_message"], "Promote staging abc123")
        self.assertEqual(call.kwargs["revision"], "main")


if __name__ == "__main__":
    unittest.main()


class PromoteTest(PublishBase):
    def promote(self):
        return publish.promote(self.data, self.graph, self.retr, pins=self.pins)

    def test_happy_path(self):
        result = self.promote()
        copy = result["manifest"]
        self.assertEqual(result["graph_revision"], "g-main-1")
        self.assertEqual(result["retrieval_revision"], "r-main-1")
        self.assertEqual(copy["datasetRevision"], "g-main-1")
        self.assertEqual(copy["retrieval"]["revision"], "r-main-1")
        self.assertIsNone(self.data["datasetRevision"])  # the input is not changed
        self.assertNotIn("revision", self.data["retrieval"])
        for client in (self.graph, self.retr):
            self.assertIn("manifest.json", client.branches["main"])
            self.assertEqual(client.merges, 1)
        self.assertEqual(self.graph.branches["main"]["manifest.json"], publish._serialise(copy))
        self.assertEqual(
            self.graph.branches["main"]["alpha/name-0001.ttl"], self.graph.branches["staging"]["alpha/name-0001.ttl"]
        )
        publish.check_release(copy)

    def test_unverified_staging_merges_nothing(self):
        del self.retr.branches["staging"]["index.sqlite"]
        with self.assertRaises(publish.PublishError) as caught:
            self.promote()
        self.assertIn("index.sqlite", str(caught.exception))
        self.assertEqual((self.graph.merges, self.retr.merges), (0, 0))
        self.assertEqual(self.graph.branches["main"], {})

    def test_rerun_after_a_failure_promotes_only_the_second(self):
        first = self.graph
        failing = mock.patch.object(self.retr, "merge", side_effect=OSError(f"boom {TOKEN}"))
        with failing, self.assertRaises(publish.PublishError):
            self.promote()
        self.assertEqual((first.merges, self.retr.merges), (1, 0))
        result = self.promote()
        self.assertEqual((first.merges, self.retr.merges), (1, 1))
        self.assertEqual(result["graph_revision"], "g-main-1")  # recovered although the copy sits on top
        self.assertEqual(first.uploads.count(("main", "manifest.json")), 1)

    def test_client_errors_are_reported_by_type_only(self):
        failing = mock.patch.object(self.graph, "merge", side_effect=OSError(f"boom {TOKEN}"))
        with failing, self.assertRaises(publish.PublishError) as caught:
            self.promote()
        self.assertIn("OSError", str(caught.exception))
        self.assertNotIn(TOKEN, str(caught.exception))
        self.graph.fail_upload = True
        with self.assertRaises(publish.PublishError) as caught:
            self.promote()
        self.assertIn("OSError", str(caught.exception))
        self.assertNotIn(TOKEN, str(caught.exception))

    def test_without_a_retrieval_record_only_the_graph_is_promoted(self):
        data = manifest.build_manifest("v1", self.build, pins=self.pins, metadata=self.metadata)
        result = publish.promote(data, self.graph, None, pins=self.pins)
        self.assertEqual(result["graph_revision"], "g-main-1")
        self.assertIsNone(result["retrieval_revision"])
        self.assertNotIn("retrieval", result["manifest"])
        self.assertEqual(self.retr.merges, 0)

    def test_failed_upload_to_the_second_repository_then_rerun(self):
        self.retr.fail_upload = True
        with self.assertRaises(publish.PublishError):
            self.promote()
        self.assertEqual((self.graph.merges, self.retr.merges), (1, 1))
        self.assertIn(("main", "manifest.json"), self.graph.uploads)
        self.retr.fail_upload = False
        result = self.promote()
        self.assertEqual((self.graph.merges, self.retr.merges), (1, 1))
        self.assertEqual(self.graph.uploads.count(("main", "manifest.json")), 1)
        self.assertEqual(self.retr.uploads.count(("main", "manifest.json")), 1)
        self.assertEqual(result["retrieval_revision"], "r-main-1")

    def test_a_blank_retrieval_revision_is_refused(self):
        copy = {"datasetRevision": "abc", "retrieval": {"revision": "   "}}
        with self.assertRaises(publish.PublishError):
            publish.check_release(copy)

    def test_rerun_after_the_copy_was_uploaded_recovers_the_revision(self):
        self.promote()
        self.assertEqual(self.graph.commit_id("main"), "g-main-2")
        self.assertEqual(self.promote()["graph_revision"], "g-main-1")

    def test_full_rerun_is_a_no_op(self):
        first = self.promote()
        uploads = (list(self.graph.uploads), list(self.retr.uploads))
        second = self.promote()
        self.assertEqual(first, second)
        self.assertEqual((self.graph.merges, self.retr.merges), (1, 1))
        self.assertEqual((self.graph.uploads, self.retr.uploads), uploads)

    def test_a_different_copy_is_replaced(self):
        self.promote()
        self.graph.branches["main"]["manifest.json"] = b"old"
        self.promote()
        self.assertEqual(self.graph.uploads.count(("main", "manifest.json")), 2)
        self.assertEqual(self.retr.uploads.count(("main", "manifest.json")), 1)

    def test_release_check_refuses_a_null_revision(self):
        for bad in (None, "", "  "):
            with self.subTest(revision=bad):
                copy = {"datasetRevision": bad, "retrieval": {"revision": "r"}}
                with self.assertRaises(publish.PublishError):
                    publish.check_release(copy)
        with self.assertRaises(publish.PublishError):
            publish.check_release({"datasetRevision": "abc", "retrieval": {}})
        publish.check_release({"datasetRevision": "abc"})
        self.assertTrue(manifest.revision_is_unset(self.data))  # the committed manifest may keep null

    def test_the_token_is_in_no_message(self):
        self.graph.fail_on = "alpha/name-0001.ttl"
        with self.assertRaises(publish.PublishError) as caught:
            self.promote()
        self.assertNotIn(TOKEN, str(caught.exception))
        self.assertNotIn(TOKEN, repr(self.graph))
