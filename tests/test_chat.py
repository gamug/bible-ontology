"""Tests for the console chat over the retrieval dataset (fake encoder, small invented data)."""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from bible_ontology import chat, retrieval_index

try:
    import numpy as np
    import pyarrow as pa
    import pyarrow.parquet as pq
except ImportError:
    np = pa = pq = None

DIM = 768
LONG = "word " * 100


def _vec(*pairs):
    v = [0] * DIM
    for index, value in pairs:
        v[index] = value
    return v


def _write_class(folder, name, rows):
    """rows: list of (id, iri, text, int8 vector list)."""
    vectors = pa.FixedSizeListArray.from_arrays(pa.array([x for r in rows for x in r[3]], type=pa.int8()), DIM)
    table = pa.table(
        {
            "id": pa.array([r[0] for r in rows], type=pa.string()),
            "iri": pa.array([r[1] for r in rows], type=pa.string()),
            "text": pa.array([r[2] for r in rows], type=pa.string()),
            "vector": vectors,
        }
    )
    pq.write_table(table, folder / f"{name}.parquet")


class FakeEncoder:
    def __call__(self, texts):
        return np.array([_vec((0, 1))] * len(texts), dtype=np.float32)


class Factory:
    def __init__(self):
        self.calls = []

    def __call__(self, model_dir, cpu):
        self.calls.append((model_dir, cpu))
        return FakeEncoder()


@unittest.skipIf(np is None or pq is None, "numpy and pyarrow are in the optional group; install them to run this test")
class ChatTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        (self.folder / "ranges.json").write_text(
            json.dumps({"dimension": DIM, "min": [-1.0] * DIM, "max": [1.0] * DIM}), encoding="utf-8"
        )
        _write_class(
            self.folder,
            "Topic",
            [
                ("a", "https://x/id/Topic/Caf%C3%A9_one", "near<br>row  with\n  spaces", _vec((0, 127))),
                ("b", "https://x/id/Topic/two", LONG, _vec((0, 100))),
                ("c", "https://x/id/Topic/three", "far", _vec((1, 127))),
            ],
        )
        _write_class(self.folder, "AiDescription", [("p", "https://other/p", "person row", _vec((0, 127)))])
        merged = {
            "names": {"https://x/id/Moses": ("AiDescription", "Moses")},
            "forms": {},
            "owners": {},
            "passages": {},
        }
        retrieval_index.write_index(self.folder / "index.sqlite", merged, {}, "fp")

    def _run(self, lines, *extra, folder=None):
        feed = iter(lines)

        def input_fn(prompt):
            try:
                return next(feed)
            except StopIteration:
                raise EOFError from None

        out, factory = io.StringIO(), Factory()
        code = chat.main(
            ["--retrieval", str(folder or self.folder), *extra], input_fn=input_fn, out=out, make_encoder=factory
        )
        return code, out.getvalue(), factory

    def test_session_prints_rows_and_names_and_quits(self):
        code, text, _ = self._run(["who is Moses", "/quit", "never read"])
        self.assertEqual(code, 0)
        self.assertIn("no Bible text and no verses", text)
        self.assertIn("Type a question; an empty line or /quit leaves.", text)
        self.assertIn("Topic", text)
        self.assertIn("AiDescription", text)
        self.assertIn("1.00  Topic/Café_one  near row with spaces", text)
        self.assertIn("1.00  https://other/p  person row", text)
        self.assertIn("Names:", text)
        self.assertIn("Moses (AiDescription)", text)

    def test_nothing_after_quit_or_an_empty_line_is_answered(self):
        for leave in ("/quit", ""):
            code, text, _ = self._run([leave, "who is Moses"])
            self.assertEqual(code, 0)
            self.assertNotIn("Names:", text)
            self.assertNotIn("Topic\n", text)

    def test_encoder_failure_is_reported_and_the_chat_goes_on(self):
        def broken(texts):
            raise chat.VectorError("the model failed")

        errors = io.StringIO()
        feed = iter(["one", "two"])
        with contextlib.redirect_stderr(errors):
            code = chat.main(
                ["--retrieval", str(self.folder)],
                input_fn=lambda prompt: next(feed, ""),
                out=io.StringIO(),
                make_encoder=lambda model_dir, cpu: broken,
            )
        self.assertEqual(code, 0)
        self.assertEqual(errors.getvalue().count("chat: the model failed"), 2)

    def test_ctrl_c_during_an_answer_leaves_quietly(self):
        def interrupted(texts):
            raise KeyboardInterrupt

        code = chat.main(
            ["--retrieval", str(self.folder)],
            input_fn=lambda prompt: "who is Moses",
            out=io.StringIO(),
            make_encoder=lambda model_dir, cpu: interrupted,
        )
        self.assertEqual(code, 0)

    def test_ends_on_empty_line_and_on_end_of_input(self):
        self.assertEqual(self._run([""])[0], 0)
        self.assertEqual(self._run(["hello"])[0], 0)

    def test_keyboard_interrupt_leaves(self):
        def input_fn(prompt):
            raise KeyboardInterrupt

        code = chat.main(
            ["--retrieval", str(self.folder)], input_fn=input_fn, out=io.StringIO(), make_encoder=Factory()
        )
        self.assertEqual(code, 0)

    def test_top_is_honoured(self):
        _, text, _ = self._run(["q", ""], "--top", "1")
        self.assertIn("Café_one", text)
        self.assertNotIn("two", text)
        _, text, _ = self._run(["q", ""])
        self.assertIn("two", text)

    def test_top_must_be_positive(self):
        with self.assertRaises(SystemExit):
            chat.main(["--top", "0"], out=io.StringIO())

    def test_long_text_cut_and_br_removed(self):
        _, text, _ = self._run(["q", ""])
        long_line = next(line for line in text.splitlines() if "two" in line)
        self.assertTrue(long_line.endswith("..."))
        self.assertNotIn("<br", text.lower())
        self.assertLessEqual(len(long_line.split("  Topic/two  ")[1]), 240)

    def test_options_reach_the_factory(self):
        _, _, factory = self._run([""])
        self.assertEqual(factory.calls, [(str(chat.DEFAULT_MODEL_DIR), True)])
        _, _, factory = self._run([""], "--gpu", "--model-dir", "m")
        self.assertEqual(factory.calls, [("m", False)])

    def test_missing_folder_fails_fast_with_one_line(self):
        factory = Factory()
        err = io.StringIO()

        with contextlib.redirect_stderr(err):
            code = chat.main(["--retrieval", str(self.folder / "nope")], out=io.StringIO(), make_encoder=factory)
        self.assertEqual(code, 1)
        lines = err.getvalue().splitlines()
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith("chat: "))
        for name in ("retrieval_rows", "retrieval_index", "retrieval_vectors"):
            self.assertIn(name, lines[0])
        self.assertEqual(factory.calls, [])

    def test_row_without_a_name_hit_still_prints(self):
        for path in self.folder.glob("*.parquet"):
            path.unlink()
        _write_class(self.folder, "Topic", [("z", "https://x/z", "zero", _vec())])
        _, text, _ = self._run(["q", ""], "--top", "1")
        self.assertIn("0.00  https://x/z  zero", text)


class HelperTest(unittest.TestCase):
    def test_tail_and_clean(self):
        self.assertEqual(chat.iri_tail("https://x/id/a/b%20c"), "a/b c")
        self.assertEqual(chat.iri_tail("https://x/y"), "https://x/y")
        self.assertEqual(chat.clean("a<BR/>b <Br>  c"), "a b c")
        self.assertEqual(len(chat.clean("x" * 500)), 240)
        self.assertTrue(chat.clean("x" * 500).endswith("..."))


if __name__ == "__main__":
    unittest.main()
