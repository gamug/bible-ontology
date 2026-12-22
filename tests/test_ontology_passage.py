"""TASK-025: ontology/passage.ttl follows docs/design/ontology-terms.md and adr-007, adr-008."""

import unittest
from pathlib import Path

from fixtures import ROOT
from rdflib import OWL, RDF, RDFS, Graph, Literal, Namespace, URIRef

BO = Namespace("https://gamug.github.io/bible-ontology/ns#")
BOOK = Namespace("https://gamug.github.io/bible-ontology/id/book/")
XSD_INTEGER = URIRef("http://www.w3.org/2001/XMLSchema#integer")
XSD_BOOLEAN = URIRef("http://www.w3.org/2001/XMLSchema#boolean")

CLASSES = {"Book", "Passage", "AlignmentClaim"}
OBJECT_PROPERTIES = {"book", "alignsTo"}
DATATYPE_PROPERTIES = {
    "usfmCode",
    "bookOrder",
    "tipnrBookCode",
    "naveBookCode",
    "openbibleBookCode",
    "fromChapter",
    "fromVerse",
    "toChapter",
    "toVerse",
    "fromOrdinal",
    "toOrdinal",
    "wholeChapter",
}
ORDER = [
    "GEN",
    "EXO",
    "LEV",
    "NUM",
    "DEU",
    "JOS",
    "JDG",
    "RUT",
    "1SA",
    "2SA",
    "1KI",
    "2KI",
    "1CH",
    "2CH",
    "EZR",
    "NEH",
    "EST",
    "JOB",
    "PSA",
    "PRO",
    "ECC",
    "SNG",
    "ISA",
    "JER",
    "LAM",
    "EZK",
    "DAN",
    "HOS",
    "JOL",
    "AMO",
    "OBA",
    "JON",
    "MIC",
    "NAM",
    "HAB",
    "ZEP",
    "HAG",
    "ZEC",
    "MAL",
    "MAT",
    "MRK",
    "LUK",
    "JHN",
    "ACT",
    "ROM",
    "1CO",
    "2CO",
    "GAL",
    "EPH",
    "PHP",
    "COL",
    "1TH",
    "2TH",
    "1TI",
    "2TI",
    "TIT",
    "PHM",
    "HEB",
    "JAS",
    "1PE",
    "2PE",
    "1JN",
    "2JN",
    "3JN",
    "JUD",
    "REV",
]

TIPNR_CODES = (
    "Gen Exo Lev Num Deu Jos Jdg Rut 1Sa 2Sa 1Ki 2Ki 1Ch 2Ch Ezr Neh Est Job Psa Pro Ecc Sng Isa Jer Lam Ezk Dan "
    "Hos Jol Amo Oba Jon Mic Nam Hab Zep Hag Zec Mal Mat Mrk Luk Jhn Act Rom 1Co 2Co Gal Eph Php Col 1Th 2Th 1Ti "
    "2Ti Tit Phm Heb Jas 1Pe 2Pe 1Jn 2Jn 3Jn Jud Rev"
)


def load() -> Graph:
    graph = Graph()
    for name in ("core.ttl", "provenance.ttl", "passage.ttl"):
        graph.parse(Path(ROOT) / "ontology" / name, format="turtle")
    return graph


def declared(graph: Graph, kind) -> set[str]:
    return {str(s).removeprefix(str(BO)) for s in graph.subjects(RDF.type, kind) if str(s).startswith(str(BO))}


class OntologyPassageTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.graph = load()

    def test_declares_the_passage_classes_beyond_core(self):
        self.assertTrue(CLASSES <= declared(self.graph, OWL.Class))
        self.assertIn((BO.AlignmentClaim, RDFS.subClassOf, BO.Claim), self.graph)

    def test_declares_the_passage_properties(self):
        self.assertTrue(OBJECT_PROPERTIES <= declared(self.graph, OWL.ObjectProperty))
        self.assertTrue(DATATYPE_PROPERTIES <= declared(self.graph, OWL.DatatypeProperty))

    def test_every_new_term_has_one_label_and_a_comment(self):
        for term in CLASSES | OBJECT_PROPERTIES | DATATYPE_PROPERTIES:
            with self.subTest(term=term):
                self.assertEqual(len(list(self.graph.objects(BO[term], RDFS.label))), 1)
                self.assertEqual(len(list(self.graph.objects(BO[term], RDFS.comment))), 1)

    def test_book_vocabulary_is_the_66_usfm_codes_in_canonical_order(self):
        books = set(self.graph.subjects(RDF.type, BO.Book))
        self.assertEqual(len(books), 66)
        self.assertEqual(len(ORDER), 66)
        for position, code in enumerate(ORDER, start=1):
            with self.subTest(code=code):
                self.assertIn(BOOK[code], books)
                self.assertEqual(self.graph.value(BOOK[code], BO.usfmCode), Literal(code))
                self.assertEqual(self.graph.value(BOOK[code], BO.bookOrder), Literal(position, datatype=XSD_INTEGER))
                self.assertEqual(len(list(self.graph.objects(BOOK[code], RDFS.label))), 1)

    def test_tipnr_book_codes_are_the_ones_found_in_the_real_file(self):
        """Read from the pinned file in TASK-047: 66 codes, none beyond a book's last chapter."""
        codes = TIPNR_CODES.split()
        self.assertEqual(len(codes), 66)
        for usfm, code in zip(ORDER, codes, strict=True):
            with self.subTest(usfm=usfm):
                self.assertEqual(list(self.graph.objects(BOOK[usfm], BO.tipnrBookCode)), [Literal(code)])
        self.assertEqual(len(list(self.graph.triples((None, BO.tipnrBookCode, None)))), 66)

    def test_nave_book_codes_are_the_ones_found_in_the_real_file(self):
        """Read from the pinned file in TASK-052: the USFM code, except Song of Solomon (So) and Jude (Jude)."""
        for usfm in ORDER:
            code = {"SNG": "So", "JUD": "Jude"}.get(usfm, usfm)
            with self.subTest(usfm=usfm):
                self.assertEqual(list(self.graph.objects(BOOK[usfm], BO.naveBookCode)), [Literal(code)])
        self.assertEqual(len(list(self.graph.triples((None, BO.naveBookCode, None)))), 66)

    def test_openbible_book_codes_are_the_ones_found_in_the_real_file(self):
        """Read from the pinned cross-references in TASK-058: 66 codes, one for each book."""
        codes = [
            "Gen",
            "Exod",
            "Lev",
            "Num",
            "Deut",
            "Josh",
            "Judg",
            "Ruth",
            "1Sam",
            "2Sam",
            "1Kgs",
            "2Kgs",
            "1Chr",
            "2Chr",
            "Ezra",
            "Neh",
            "Esth",
            "Job",
            "Ps",
            "Prov",
            "Eccl",
            "Song",
            "Isa",
            "Jer",
            "Lam",
            "Ezek",
            "Dan",
            "Hos",
            "Joel",
            "Amos",
            "Obad",
            "Jonah",
            "Mic",
            "Nah",
            "Hab",
            "Zeph",
            "Hag",
            "Zech",
            "Mal",
            "Matt",
            "Mark",
            "Luke",
            "John",
            "Acts",
            "Rom",
            "1Cor",
            "2Cor",
            "Gal",
            "Eph",
            "Phil",
            "Col",
            "1Thess",
            "2Thess",
            "1Tim",
            "2Tim",
            "Titus",
            "Phlm",
            "Heb",
            "Jas",
            "1Pet",
            "2Pet",
            "1John",
            "2John",
            "3John",
            "Jude",
            "Rev",
        ]
        self.assertEqual(len(codes), 66)
        for usfm, code in zip(ORDER, codes, strict=True):
            with self.subTest(usfm=usfm):
                self.assertEqual(list(self.graph.objects(BOOK[usfm], BO.openbibleBookCode)), [Literal(code)])
        self.assertEqual(len(list(self.graph.triples((None, BO.openbibleBookCode, None)))), 66)

    def test_passage_endpoints_and_ordinals(self):
        for prop in ("fromChapter", "fromVerse", "toChapter", "toVerse", "fromOrdinal", "toOrdinal"):
            with self.subTest(prop=prop):
                self.assertEqual(list(self.graph.objects(BO[prop], RDFS.domain)), [BO.Passage])
                self.assertEqual(list(self.graph.objects(BO[prop], RDFS.range)), [XSD_INTEGER])
        self.assertEqual(list(self.graph.objects(BO.wholeChapter, RDFS.range)), [XSD_BOOLEAN])

    def test_ordinal_rule_and_whole_chapter_sentinel_are_documented(self):
        ordinal = " ".join(
            str(c) for p in ("fromOrdinal", "toOrdinal") for c in self.graph.objects(BO[p], RDFS.comment)
        )
        self.assertIn("1000000", ordinal)
        self.assertIn("1000", ordinal)
        whole = str(self.graph.value(BO.wholeChapter, RDFS.comment))
        self.assertIn("999", whole)

    def test_book_link_and_alignment(self):
        self.assertEqual(list(self.graph.objects(BO.book, RDFS.domain)), [BO.Passage])
        self.assertEqual(list(self.graph.objects(BO.book, RDFS.range)), [BO.Book])
        self.assertIn((BO.alignsTo, RDF.type, OWL.SymmetricProperty), self.graph)
        self.assertEqual(list(self.graph.objects(BO.alignsTo, RDFS.domain)), [BO.Passage])
        self.assertEqual(list(self.graph.objects(BO.alignsTo, RDFS.range)), [BO.Passage])

    def test_single_valued_properties_are_functional(self):
        single = {
            "book",
            "usfmCode",
            "bookOrder",
            "fromChapter",
            "fromVerse",
            "toChapter",
            "toVerse",
            "fromOrdinal",
            "toOrdinal",
            "wholeChapter",
        }
        for name in sorted(single):
            with self.subTest(prop=name):
                self.assertIn((BO[name], RDF.type, OWL.FunctionalProperty), self.graph)
        for name in ("alignsTo", "tipnrBookCode", "naveBookCode", "openbibleBookCode"):
            with self.subTest(prop=name):
                self.assertNotIn((BO[name], RDF.type, OWL.FunctionalProperty), self.graph)

    def test_no_identity_axioms(self):
        for predicate in (OWL.sameAs, OWL.equivalentClass, OWL.equivalentProperty):
            with self.subTest(predicate=predicate):
                self.assertEqual(list(self.graph.triples((None, predicate, None))), [])


if __name__ == "__main__":
    unittest.main()
