"""TASK-087: progress bars show every stage and never change what is written (adr-026)."""

import io
import unittest
from contextlib import redirect_stderr

from bible_ontology import progress
from bible_ontology.checking import Progress


class TrackTest(unittest.TestCase):
    def tearDown(self):
        progress.enable(False)

    def test_off_returns_the_same_object_and_prints_nothing(self):
        items = [1, 2, 3]
        err = io.StringIO()
        with redirect_stderr(err):
            self.assertIs(progress.track(items, "rows"), items)
        self.assertEqual(err.getvalue(), "")

    def test_on_yields_every_item_once_in_order_and_counts_them(self):
        progress.enable(True)
        err = io.StringIO()
        with redirect_stderr(err):
            self.assertEqual(list(progress.track(iter(range(7)), "rows")), list(range(7)))
        self.assertIn("rows", err.getvalue())
        self.assertIn("7", err.getvalue())

    def test_on_uses_the_length_as_the_total_when_there_is_one(self):
        progress.enable(True)
        err = io.StringIO()
        with redirect_stderr(err):
            list(progress.track(["a", "b", "c", "d"], "rows"))
        self.assertIn("4/4", err.getvalue())


class ChunkBarTest(unittest.TestCase):
    def tearDown(self):
        progress.enable(False)

    def state(self, done, reused=0):
        return Progress(
            chunks=4, done=done, reused=reused, nodes=40, nodes_done=done * 10, warnings=2, violations=0, elapsed=1.0
        )

    def test_the_bar_follows_the_chunks_and_shows_warnings_and_reused(self):
        progress.enable(True)
        err = io.StringIO()
        with redirect_stderr(err):
            bar = progress.ChunkBar()
            for done in (1, 2, 4):
                bar(self.state(done, reused=1))
        text = err.getvalue()
        self.assertIn("4/4", text)
        self.assertIn("warnings=2", text)
        self.assertIn("reused=1", text)

    def test_a_bar_that_is_never_finished_can_be_closed(self):
        progress.enable(True)
        with redirect_stderr(io.StringIO()):
            bar = progress.ChunkBar()
            bar(self.state(1))
            bar.close()
            bar.close()


if __name__ == "__main__":
    unittest.main()
