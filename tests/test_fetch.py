"""TASK-043: pinned files are cached and verified; anything else stops the run (UC-003-EX2)."""

import hashlib
import tempfile
import unittest
from pathlib import Path

from bible_ontology.fetch import CACHE, FetchError, fetch
from bible_ontology.pins import InputFile, Source


class FetchTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.upstream = self.root / "upstream"
        self.upstream.mkdir()
        self.cache = self.root / "cache"

    def pin(self, **contents) -> Source:
        files = []
        for name, content in contents.items():
            path = self.upstream / name
            path.write_bytes(content)
            files.append(InputFile(name, path.as_uri(), hashlib.sha256(content).hexdigest()))
        return Source("demo", "Demo", "1", "CC BY 4.0", "Demo", "https://example.org", "None.", tuple(files))

    def cached(self) -> list[str]:
        return sorted(p.relative_to(self.cache).as_posix() for p in self.cache.rglob("*") if p.is_file())

    def test_downloads_into_the_cache(self):
        paths = fetch(self.pin(a=b"one", b=b"two"), self.cache)
        self.assertEqual({name: path.read_bytes() for name, path in paths.items()}, {"a": b"one", "b": b"two"})
        self.assertEqual(self.cached(), ["demo/a", "demo/b"])

    def test_a_kept_copy_is_used_when_upstream_is_gone_or_changed(self):
        pin = self.pin(a=b"one")
        fetch(pin, self.cache)
        (self.upstream / "a").unlink()
        self.assertEqual(fetch(pin, self.cache)["a"].read_bytes(), b"one")

    def test_a_changed_upstream_file_stops_the_run_and_is_not_kept(self):
        pin = self.pin(a=b"one")
        (self.upstream / "a").write_bytes(b"new")
        with self.assertRaisesRegex(FetchError, "demo/a"):
            fetch(pin, self.cache)
        self.assertEqual(self.cached(), [])

    def test_an_unavailable_file_stops_the_run(self):
        pin = self.pin(a=b"one", b=b"two")
        (self.upstream / "b").unlink()
        with self.assertRaisesRegex(FetchError, "demo/b"):
            fetch(pin, self.cache)
        self.assertEqual(self.cached(), ["demo/a"])

    def test_a_kept_copy_that_differs_is_reported_and_not_overwritten(self):
        pin = self.pin(a=b"one")
        kept = fetch(pin, self.cache)["a"]
        kept.write_bytes(b"edited")
        with self.assertRaisesRegex(FetchError, "demo/a"):
            fetch(pin, self.cache)
        self.assertEqual(kept.read_bytes(), b"edited")

    def test_the_default_cache_is_ignored_by_git(self):
        ignored = (Path(__file__).parents[1] / ".gitignore").read_text(encoding="utf-8").splitlines()
        self.assertIn(".cache", ignored)
        self.assertEqual(CACHE.parts[-2:], (".cache", "sources"))


if __name__ == "__main__":
    unittest.main()
