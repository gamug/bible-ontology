"""TASK-039: passages become deterministic Turtle that passes the passage shapes."""

import os
import subprocess
import sys
import unittest

from fixtures import ROOT
from pyshacl import validate
from rdflib import RDF, Graph, URIRef
from shacl_helper import ONTOLOGY

from bible_ontology.passage import BO, Passage, chapters, ontology_books
from bible_ontology.triples import add_passage, passage_turtle

GEN = ontology_books().by_usfm("GEN")
JOB = ontology_books().by_usfm("JOB")
PASSAGES = [Passage(GEN, 1, 2, 1, 2), Passage(JOB, 1, 3, 2, 4), chapters(GEN, 3), chapters(GEN, 1, 3)]


class PassageTriplesTest(unittest.TestCase):
    def test_one_node_per_key(self):
        data = Graph()
        first = add_passage(data, Passage(GEN, 3, 1, 3, 999))
        size = len(data)
        self.assertEqual(add_passage(data, chapters(GEN, 3)), first)
        self.assertEqual(first, URIRef("https://gamug.github.io/bible-ontology/id/passage/GEN.3"))
        self.assertEqual(len(data), size)

    def test_turtle_reads_back_and_passes_the_shapes(self):
        data = Graph().parse(data=passage_turtle(PASSAGES), format="turtle")
        self.assertEqual(len(set(data.subjects(RDF.type, BO.Passage))), 4)
        self.assertEqual(len(set(data.subjects(BO.wholeChapter, None))), 1)
        for path in sorted(ONTOLOGY.glob("*.ttl")):
            data.parse(path, format="turtle")
        rules = Graph().parse(ONTOLOGY / "shapes" / "passage.ttl", format="turtle")
        conforms, _, report = validate(data, shacl_graph=rules, inference="none")
        self.assertTrue(conforms, report)

    def test_same_bytes_on_every_run(self):
        script = (
            "import sys\n"
            "from bible_ontology.passage import chapters, ontology_books\n"
            "from bible_ontology.triples import passage_turtle\n"
            "books = ontology_books()\n"
            "refs = [chapters(books.by_usfm(c), n) for c in ('GEN', 'JOB', 'REV') for n in range(1, 8)]\n"
            "sys.stdout.buffer.write(passage_turtle(refs[::int(sys.argv[1])]).encode())\n"
        )
        outputs = set()
        for seed, order in (("1", "1"), ("2", "-1"), ("3", "1")):
            env = {**os.environ, "PYTHONHASHSEED": seed, "PYTHONPATH": os.path.join(ROOT, "src")}
            run = subprocess.run([sys.executable, "-c", script, order], env=env, capture_output=True, check=True)
            outputs.add(run.stdout)
        self.assertEqual(len(outputs), 1)
        self.assertNotIn(b"\r", outputs.pop())


if __name__ == "__main__":
    unittest.main()
