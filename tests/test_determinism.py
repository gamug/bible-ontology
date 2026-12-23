"""TASK-108: the output bytes do not depend on the hash seed, the working folder or the platform (FR-016, adr-009).

Each converter of `convert.CONVERTERS` runs on its invented fixture in separate Python processes with different
`PYTHONHASHSEED` values, from different working folders and into different output folders (the two AI converters with
the same saved answers and no network). Every byte of the output folders must be equal, and no shard or report may
hold a carriage return, a backslash path separator or the path of a folder it was made in.
"""

import os
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path
from unittest import mock

from output_bytes import folder_bytes

from bible_ontology.convert import CONVERTERS

RUNNER = Path(__file__).parent / "determinism_runner.py"
SEEDS = ("0", "1", "2", "7", "4242")
FIXTURES = {
    "tipnr", "nave", "cross-references", "topic-scores", "geocoding", "name-match", "name-match-ai",
    "place-match", "place-match-ai", "tvtms",
}  # fmt: skip


class Run:
    """One converter run in its own process; the folders it was given and what it wrote."""

    def __init__(self, root: Path, number: int, name: str, seed: str):
        self.cwd, self.out = root / f"cwd{number}", root / f"out{number}"
        self.cwd.mkdir()
        # No API key reaches the child: the AI converters must read saved answers only.
        env = {k: v for k, v in os.environ.items() if k not in ("LLM_API_KEY", "HF_TOKEN")}
        env["PYTHONHASHSEED"] = seed
        self.done = subprocess.run(
            [sys.executable, str(RUNNER), name, str(self.out)],
            check=False,
            cwd=self.cwd,
            env=env,
            capture_output=True,
            text=True,
            timeout=300,
        )
        self.files = folder_bytes(self.out)


class DeterminismTest(unittest.TestCase):
    def test_every_converter_has_a_fixture_here(self):
        self.assertEqual(set(CONVERTERS), FIXTURES)

    @mock.patch.dict(os.environ, {"LLM_API_KEY": "canary", "HF_TOKEN": "canary"})
    def test_a_converter_gives_the_same_bytes_whatever_the_seed_and_the_working_folder(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name in sorted(CONVERTERS):
                with self.subTest(converter=name):
                    base = root / name
                    base.mkdir()
                    with ThreadPoolExecutor(len(SEEDS)) as pool:
                        runs = list(pool.map(partial(self.start, base, name), enumerate(SEEDS)))
                    for run in runs:
                        self.assertEqual(run.done.returncode, 0, run.done.stderr[-2000:])
                    first = runs[0].files
                    self.assertIn(f"{name}.report.tsv", first)
                    self.assertTrue(any(path.endswith(".ttl") for path in first), sorted(first))
                    for run in runs[1:]:
                        self.assertEqual(run.files, first)
                    for run in runs:
                        self.check_text(name, run)

    @staticmethod
    def start(base: Path, name: str, numbered: tuple[int, str]) -> Run:
        return Run(base, numbered[0], name, numbered[1])

    def check_text(self, name: str, run: Run) -> None:
        """No carriage return, no backslash and no path of the folders of the run in a shard or a report."""
        folders = [str(run.cwd), str(run.out), run.cwd.as_posix(), run.out.as_posix(), tempfile.gettempdir()]
        for path, content in run.files.items():
            with self.subTest(converter=name, file=path):
                self.assertNotIn(b"\r", content)
                self.assertNotIn(b"\\", content)
                for where in folders:
                    self.assertNotIn(where.encode("utf-8"), content)


if __name__ == "__main__":
    unittest.main()
