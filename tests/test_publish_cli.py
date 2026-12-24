"""TASK-127: the publish command line, against fake Hub clients (adr-036). Nothing here touches the network."""

import contextlib
import io
import json
import tempfile
from pathlib import Path
from unittest import mock

from test_publish import TOKEN, PublishBase

from bible_ontology import publish


class CliTest(PublishBase):
    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name)
        self.data["tag"] = "v0.1.0"
        self.manifest = self.tmp / "v0.1.0.json"
        self.manifest.write_text(json.dumps(self.data), encoding="utf-8")
        self.env = self.enterContext(mock.patch.dict("os.environ", {"HF_TOKEN": TOKEN}))

    def run_cli(self, *args, tag="v0.1.0"):
        out, err = io.StringIO(), io.StringIO()

        def make(repository, token):
            return {publish.GRAPH_REPOSITORY: self.graph, publish.RETRIEVAL_REPOSITORY: self.retr}[repository]

        argv = ["--tag", tag, "--manifest", str(self.manifest), *args]
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = publish.main(argv, make_client=make, pins=self.pins)
        self.assertNotIn(TOKEN, out.getvalue() + err.getvalue())
        return code, out.getvalue(), err.getvalue()

    def test_dry_run_changes_nothing(self):
        code, out, _ = self.run_cli()
        self.assertEqual(code, 0)
        self.assertIn("dry run", out)
        for client in (self.graph, self.retr):
            self.assertEqual((client.merges, client.uploads), (0, []))
            self.assertEqual(client.branches["main"], {})

    def test_promote_merges_and_writes_the_copy(self):
        out_file = self.tmp / "sub" / "copy.json"
        code, _, _ = self.run_cli("--promote", "--out", str(out_file))
        self.assertEqual(code, 0)
        self.assertEqual((self.graph.merges, self.retr.merges), (1, 1))
        copy = json.loads(out_file.read_text(encoding="utf-8"))
        self.assertTrue(copy["datasetRevision"])
        self.assertTrue(copy["retrieval"]["revision"])

    def test_default_out_path(self):
        import os

        cwd = os.getcwd()
        os.chdir(self.tmp)
        self.addCleanup(os.chdir, cwd)
        code, _, _ = self.run_cli("--promote")
        self.assertEqual(code, 0)
        self.assertTrue((self.tmp / "build" / "release-v0.1.0.json").is_file())

    def test_download_keeps_the_files(self):
        keep = self.tmp / "staged"
        code, _, _ = self.run_cli("--download", str(keep))
        self.assertEqual(code, 0)
        self.assertTrue((keep / "graph" / "alpha" / "name-0001.ttl").is_file())
        self.assertTrue((keep / "retrieval" / "index.sqlite").is_file())

    def test_missing_token_is_refused(self):
        del __import__("os").environ["HF_TOKEN"]
        code, _, err = self.run_cli()
        self.assertEqual(code, 2)
        self.assertIn("HF_TOKEN", err)
        self.assertEqual(self.graph.merges, 0)

    def test_verification_failure_is_nonzero_and_promotes_nothing(self):
        del self.graph.branches["staging"]["alpha/name-0001.ttl"]
        for extra in ([], ["--promote"]):
            code, _, err = self.run_cli(*extra)
            self.assertEqual(code, 1)
            self.assertIn("alpha/name-0001.ttl", err)
        self.assertEqual((self.graph.merges, self.retr.merges), (0, 0))

    def test_a_download_error_does_not_leak_the_token(self):
        self.graph.fail_on = "alpha/name-0001.ttl"
        code, out, err = self.run_cli()
        self.assertEqual(code, 1)
        self.assertNotIn(TOKEN, out + err)

    def test_a_manifest_without_a_tag_is_refused(self):
        del self.data["tag"]
        self.manifest.write_text(json.dumps(self.data), encoding="utf-8")
        code, _, _ = self.run_cli()
        self.assertEqual(code, 2)
        self.assertEqual(self.graph.downloaded, [])

    def test_a_client_error_is_one_line_without_the_token(self):
        with mock.patch.object(self.graph, "list_files", side_effect=OSError(f"down {TOKEN}")):
            code, _, err = self.run_cli()
        self.assertEqual(code, 1)
        self.assertIn("OSError", err)

    def test_tag_mismatch_is_refused(self):
        code, _, err = self.run_cli(tag="v9.9.9")
        self.assertEqual(code, 2)
        self.assertIn("v0.1.0", err)
        self.assertEqual(self.graph.downloaded, [])
