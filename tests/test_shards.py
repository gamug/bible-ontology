"""TASK-045: graph content is written as sorted, size-capped shards, all or nothing (adr-009)."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from rdflib import RDF, BNode, Graph, Literal, Namespace, URIRef

from bible_ontology.passage import BO
from bible_ontology.shards import LIMIT, ShardError, write_shards

EX = Namespace("https://example.org/fixture/")


def people(count: int, order: int = 1) -> Graph:
    graph = Graph()
    for i in range(count)[::order]:
        node = EX[f"p{i:03}"]
        graph.add((node, BO.labelEn, Literal(f"name {i}")))
        graph.add((node, RDF.type, BO.Person))
        graph.add((node, BO.sourceTag, Literal(f"t{i}")))
    return graph


class ShardTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.out = Path(folder.name)

    def files(self) -> dict[str, bytes]:
        return {p.relative_to(self.out).as_posix(): p.read_bytes() for p in sorted(self.out.rglob("*")) if p.is_file()}

    def test_one_file_per_kind_under_the_source(self):
        paths = write_shards(self.out, "demo", {"person": people(2), "source": people(1)})
        self.assertEqual(list(self.files()), ["demo/person-0001.ttl", "demo/source-0001.ttl"])
        self.assertEqual([p.relative_to(self.out).as_posix() for p in paths], list(self.files()))
        self.assertEqual(LIMIT, 50 * 1024 * 1024)

    def test_shards_stay_under_the_limit_and_keep_subjects_whole_and_sorted(self):
        graph = people(40)
        paths = write_shards(self.out, "demo", {"person": graph}, limit=600)
        self.assertGreater(len(paths), 2)
        read, subjects, headers = Graph(), [], set()
        for path in paths:
            content = path.read_bytes()
            self.assertLessEqual(len(content), 600)
            self.assertNotIn(b"\r", content)
            blocks = content.decode().split("\n\n")
            headers.add(blocks[0])
            subjects += [block.split()[0] for block in blocks[1:] if block.strip()]
            read.parse(data=content, format="turtle")
        self.assertEqual(len(headers), 1)
        self.assertEqual(subjects, sorted(subjects))
        self.assertEqual(len(subjects), 40)
        self.assertEqual(set(read), set(graph))

    def test_the_same_graph_gives_the_same_bytes(self):
        write_shards(self.out, "demo", {"person": people(30)}, limit=600)
        first = self.files()
        write_shards(self.out, "demo", {"person": people(30, order=-1)}, limit=600)
        self.assertEqual(self.files(), first)

    def test_values_survive_the_round_trip(self):
        graph = Graph()
        for i, text in enumerate(['say "x"', "two\nlines", "cr\rhere", "back\\slash", '"""', 'ends"', "אַבְרָהָם"]):
            graph.add((EX[f"n{i}"], BO.originalText, Literal(text)))
        for value in (
            Literal(1001001),
            Literal(True),
            Literal("1.50", datatype=URIRef("http://www.w3.org/2001/XMLSchema#decimal")),
        ):
            graph.add((EX.values, BO.score, value))
        graph.add((BO.example, BO.source, URIRef("https://example.org/a.b(c)%40d")))
        [path] = write_shards(self.out, "demo", {"value": graph})
        self.assertEqual(set(Graph().parse(path, format="turtle")), set(graph))

    def test_a_new_run_replaces_the_old_shards(self):
        write_shards(self.out, "demo", {"person": people(40)}, limit=600)
        write_shards(self.out, "demo", {"person": people(1)}, limit=600)
        self.assertEqual(list(self.files()), ["demo/person-0001.ttl"])

    def test_a_failure_writes_nothing_and_keeps_the_old_output(self):
        write_shards(self.out, "demo", {"person": people(3)})
        before = self.files()
        text = Graph()
        text.add((EX.a, BO.verseText, Literal("invented words")))
        blank = Graph()
        blank.add((BNode(), BO.labelEn, Literal("x")))
        broken = Graph()
        broken.add((EX.a, BO.source, URIRef("https://example.org/a b")))
        for label, kinds, limit in (
            ("unapproved text", {"person": people(1), "text": text}, LIMIT),
            ("blank node", {"person": people(1), "blank": blank}, LIMIT),
            ("broken IRI", {"person": people(1), "broken": broken}, LIMIT),
            ("subject over the limit", {"person": people(1)}, 100),
            ("path as kind", {"../person": people(1)}, LIMIT),
        ):
            with self.subTest(label), self.assertRaises(ShardError) as raised:
                write_shards(self.out, "demo", kinds, limit=limit)
            self.assertEqual(self.files(), before)
            self.assertNotIn("invented words", str(raised.exception))

    def test_a_failed_swap_keeps_the_old_output(self):
        write_shards(self.out, "demo", {"person": people(3)})
        before = self.files()
        rename = Path.rename

        def fail_for_the_new_folder(path, target):
            if path.name == "demo.partial":
                raise OSError("locked")
            return rename(path, target)

        with patch.object(Path, "rename", fail_for_the_new_folder), self.assertRaises(OSError):
            write_shards(self.out, "demo", {"person": people(1)})
        self.assertEqual({name: c for name, c in self.files().items() if name.startswith("demo/")}, before)

    def test_a_folder_holding_anything_else_is_left_alone(self):
        (self.out / "demo").mkdir()
        (self.out / "demo" / "notes.txt").write_text("keep", encoding="utf-8")
        with self.assertRaises(ShardError):
            write_shards(self.out, "demo", {"person": people(1)})
        self.assertEqual(list(self.files()), ["demo/notes.txt"])


if __name__ == "__main__":
    unittest.main()
