"""Tests for the search over the retrieval dataset (fake encoder, small invented data)."""

import json
import tempfile
import unittest
from pathlib import Path

from bible_ontology import retrieval_index
from bible_ontology import retrieval_search as rs

try:
    import numpy as np
    import pyarrow as pa
    import pyarrow.parquet as pq
except ImportError:
    np = pa = pq = None

DIM = 768


def _vec(*pairs):
    v = [0] * DIM
    for index, value in pairs:
        v[index] = value
    return v


def _write_class(folder, name, rows):
    """rows: list of (id, text, int8 vector list)."""
    vectors = pa.FixedSizeListArray.from_arrays(pa.array([x for r in rows for x in r[2]], type=pa.int8()), DIM)
    table = pa.table(
        {
            "id": pa.array([r[0] for r in rows], type=pa.string()),
            "iri": pa.array([f"https://x/{r[0]}" for r in rows], type=pa.string()),
            "text": pa.array([r[1] for r in rows], type=pa.string()),
            "vector": vectors,
        }
    )
    pq.write_table(table, folder / f"{name}.parquet")


class FakeEncoder:
    def __init__(self, vector):
        self.vector = vector
        self.seen = []

    def __call__(self, texts):
        self.seen.append(list(texts))
        return np.array([self.vector] * len(texts), dtype=np.float32)


@unittest.skipIf(np is None or pq is None, "numpy and pyarrow are in the optional group; install them to run this test")
class RetrieverTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        # ranges -1..1 : q=127 -> 1.0, q=-127 -> -1.0, q=0 -> 0.0 (center of 254 scale is 127 -> min+127/254*2 = 0)
        (self.folder / "ranges.json").write_text(
            json.dumps({"dimension": DIM, "min": [-1.0] * DIM, "max": [1.0] * DIM}), encoding="utf-8"
        )
        _write_class(
            self.folder,
            "Topic",
            [
                ("a", "near", _vec((0, 127))),
                ("b", "orthogonal", _vec((1, 127))),
                ("c", "zero", _vec()),
            ],
        )
        _write_class(self.folder, "AiDescription", [("p", "person row", _vec((0, 127)))])
        merged = {"names": {"https://x/Moses": ("AiDescription", "Moses")}, "forms": {}, "owners": {}, "passages": {}}
        retrieval_index.write_index(self.folder / "index.sqlite", merged, {}, "fp")

    def _retriever(self):
        encoder = FakeEncoder(_vec((0, 1)))
        return rs.Retriever(self.folder, encoder), encoder

    def test_prefix_and_nearest_first(self):
        retriever, encoder = self._retriever()
        hits = retriever.search("who is Moses")["Topic"]
        self.assertEqual(encoder.seen, [["query: who is Moses"]])
        self.assertEqual(hits[0].id, "a")
        self.assertAlmostEqual(hits[0].score, 1.0, places=4)
        self.assertEqual(hits[0].iri, "https://x/a")
        self.assertEqual(hits[0].text, "near")
        self.assertGreaterEqual(hits[0].score, hits[1].score)

    def test_top_limits(self):
        retriever, _ = self._retriever()
        self.assertEqual(len(retriever.search("q", top=2)["Topic"]), 2)
        self.assertEqual(len(retriever.search("q", top=1)["Topic"]), 1)

    def test_zero_row_scores_zero(self):
        retriever, _ = self._retriever()
        hits = {h.id: h for h in retriever.search("q", top=3)["Topic"]}
        self.assertEqual(hits["c"].score, 0.0)

    def test_classes_separate_and_missing_skipped(self):
        retriever, _ = self._retriever()
        result = retriever.search("q")
        self.assertEqual(set(result), {"Topic", "AiDescription"})
        self.assertEqual([h.id for h in result["AiDescription"]], ["p"])
        self.assertEqual(retriever.counts, {"Topic": 3, "AiDescription": 1})

    def test_cosine_ignores_query_length_and_orders_shuffled_rows(self):
        _write_class(
            self.folder,
            "Topic",
            [
                ("low", "low", _vec((0, 30), (1, 127))),
                ("high", "high", _vec((0, 127))),
                ("mid", "mid", _vec((0, 127), (1, 60))),
            ],
        )
        encoder = FakeEncoder(_vec((0, 5)))  # not a unit vector
        hits = rs.Retriever(self.folder, encoder).search("q", top=3)["Topic"]
        self.assertEqual([h.id for h in hits], ["high", "mid", "low"])
        self.assertAlmostEqual(hits[0].score, 1.0, places=5)
        self.assertLess(hits[2].score, hits[1].score)

    def test_top_zero_or_negative_gives_no_rows(self):
        retriever, _ = self._retriever()
        self.assertEqual(retriever.search("q", top=0)["Topic"], [])
        self.assertEqual(retriever.search("q", top=-2)["Topic"], [])

    def test_names_limit(self):
        retriever, _ = self._retriever()
        self.assertEqual(retriever.names("Moses", limit=0), [])

    def test_blank_question(self):
        retriever, encoder = self._retriever()
        self.assertEqual(retriever.search("   "), {})
        self.assertEqual(encoder.seen, [])
        self.assertEqual(retriever.names("  "), [])

    def test_names(self):
        retriever, _ = self._retriever()
        hits = retriever.names("who is Moses?")
        self.assertEqual([(h.label, h.kind, h.iri) for h in hits], [("Moses", "AiDescription", "https://x/Moses")])
        self.assertEqual(retriever.names("Zzyzx"), [])

    def test_hostile_question_no_error(self):
        retriever, _ = self._retriever()
        for question in ['say "hi', "a*", "AND", "NEAR(", "x OR", "col:umn ^ - (", "NOT Moses"]:
            retriever.names(question)

    def test_names_without_index(self):
        (self.folder / "index.sqlite").unlink()
        retriever, _ = self._retriever()
        self.assertEqual(retriever.names("Moses"), [])


@unittest.skipIf(np is None or pq is None, "numpy and pyarrow are in the optional group; install them to run this test")
class RetrieverErrorTest(unittest.TestCase):
    def test_missing_folder(self):
        with tempfile.TemporaryDirectory() as tmp, self.assertRaises(rs.SearchError):
            rs.Retriever(Path(tmp) / "nope", lambda t: None)

    def test_missing_ranges(self):
        with tempfile.TemporaryDirectory() as tmp:
            _write_class(Path(tmp), "Topic", [("a", "t", _vec())])
            with self.assertRaises(rs.SearchError):
                rs.Retriever(Path(tmp), lambda t: None)

    def test_no_parquet(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "ranges.json").write_text(json.dumps({"dimension": DIM, "min": [0] * DIM, "max": [1] * DIM}))
            with self.assertRaises(rs.SearchError):
                rs.Retriever(Path(tmp), lambda t: None)


if __name__ == "__main__":
    unittest.main()


@unittest.skipIf(np is None or pq is None, "numpy and pyarrow are in the optional group; install them to run this test")
class RetrieverDamagedFilesTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self._ranges([-1.0] * DIM, [1.0] * DIM)
        _write_class(self.folder, "Topic", [("a", "a", _vec((0, 127))), ("b", "b", _vec((0, 127)))])

    def _ranges(self, lo, hi):
        (self.folder / "ranges.json").write_text(json.dumps({"min": lo, "max": hi}), encoding="utf-8")

    def test_ranges_of_other_length_than_vectors(self):
        self._ranges([-1.0] * 10, [1.0] * 10)
        with self.assertRaisesRegex(rs.SearchError, "768 values, ranges.json has 10"):
            rs.Retriever(self.folder, FakeEncoder(_vec()))

    def test_min_and_max_of_different_length(self):
        self._ranges([-1.0] * DIM, [1.0] * 5)
        with self.assertRaisesRegex(rs.SearchError, "same length"):
            rs.Retriever(self.folder, FakeEncoder(_vec()))

    def test_ranges_that_are_not_lists(self):
        self._ranges(-1.0, 1.0)
        with self.assertRaisesRegex(rs.SearchError, "same length"):
            rs.Retriever(self.folder, FakeEncoder(_vec()))

    def test_corrupt_parquet_names_the_file(self):
        (self.folder / "Topic.parquet").write_bytes(b"not a parquet file")
        with self.assertRaisesRegex(rs.SearchError, "Topic.parquet could not be read"):
            rs.Retriever(self.folder, FakeEncoder(_vec()))

    def test_encoder_of_other_width(self):
        retriever = rs.Retriever(self.folder, lambda texts: np.ones((1, 5), dtype=np.float32))
        with self.assertRaisesRegex(rs.SearchError, "encoder gave 5 values"):
            retriever.search("q")

    def test_ties_keep_the_file_order(self):
        retriever = rs.Retriever(self.folder, FakeEncoder(_vec((0, 1))))
        self.assertEqual([h.id for h in retriever.search("q", top=1)["Topic"]], ["a"])

    def test_index_without_names_table(self):
        import sqlite3

        sqlite3.connect(self.folder / "index.sqlite").close()
        retriever = rs.Retriever(self.folder, FakeEncoder(_vec()))
        with self.assertRaisesRegex(rs.SearchError, "rebuild it"):
            retriever.names("Moses")

    def test_ranges_other_than_minus_one_to_one(self):
        self._ranges([0.0] * DIM, [2.0] * DIM)  # q=127 -> 2.0, q=0 -> 1.0
        _write_class(self.folder, "Topic", [("a", "a", _vec((0, 127))), ("b", "b", _vec((1, 127)))])
        hits = rs.Retriever(self.folder, FakeEncoder(_vec((0, 1)))).search("q", top=2)["Topic"]
        self.assertEqual([h.id for h in hits], ["a", "b"])
        self.assertGreater(hits[0].score, hits[1].score)
