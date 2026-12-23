"""TASK-109: the AI-written TIPNR descriptions become `AiDescription` nodes in their own shard (FR-017, adr-013)."""

import hashlib
import tempfile
import unittest
from pathlib import Path

from output_bytes import folder_bytes
from pyshacl import validate
from rdflib import RDF, Graph, Literal
from shacl_helper import ONTOLOGY
from tipnr_text import FIELDS, PREAMBLE_WITH_NOTES, document, form, person, place, zorin

from bible_ontology.claims import add_source, source_iri
from bible_ontology.passage import BASE, BO
from bible_ontology.pins import InputFile, Source, load_pins
from bible_ontology.shards import write_shards
from bible_ontology.tipnr import ai_notes, parse
from bible_ontology.tipnr_import import convert, description_node, entity_node


def pin_for(text: str) -> Source:
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    files = (InputFile("tipnr.txt", "https://example.org/tipnr.txt", digest),)
    return Source("tipnr", "TIPNR", "abc123", "CC BY 4.0", "Credit", "https://example.org", "Changed.", files)


class NotesTest(unittest.TestCase):
    def test_the_header_states_the_model_and_date_of_three_fields(self):
        notes = ai_notes(document(zorin(), preamble=PREAMBLE_WITH_NOTES))
        self.assertEqual(
            notes,
            {name: ("Claude 3 Opus", "April 2024") for name in ("Brief", "Short", "Article")},
        )

    def test_a_header_that_states_nothing_gives_no_notes(self):
        self.assertEqual(ai_notes(document(zorin())), {})

    def test_only_the_header_is_read_not_the_records(self):
        record = zorin()
        record.append("@Brief= Adapted from the output by Claude 3 Opus AI in April 2024")
        self.assertEqual(ai_notes(document(record)), {})

    def test_a_field_stated_twice_in_the_header_keeps_the_first_statement(self):
        first = "* @Brief= one.  Adapted from the output by Claude 3 Opus AI in April 2024"
        second = "* @Brief= again.  Adapted from the output by Other Model AI in May 2025"
        self.assertEqual(
            ai_notes(document(zorin(), preamble=("x", first, second, ""))), {"Brief": ("Claude 3 Opus", "April 2024")}
        )


class DescriptionTest(unittest.TestCase):
    def convert(self, text: str, source: Source | None = None):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "tipnr.txt"
        path.write_text(text, encoding="utf-8", newline="")
        return convert({"tipnr.txt": path}, source or pin_for(text))

    def graph(self, text: str) -> Graph:
        return self.convert(text).kinds["description"]

    def values(self, graph: Graph, field: str):
        node = next(n for n in graph.subjects(BO.aiField, Literal(field)))
        return {
            name: graph.value(node, BO[name])
            for name in ("aiGenerated", "aiModel", "generatedOn", "descriptionText", "describes", "source")
        }

    def test_each_non_empty_field_is_one_ai_description_with_the_header_model_and_date(self):
        graph = self.graph(document(zorin(), preamble=PREAMBLE_WITH_NOTES))
        nodes = set(graph.subjects(RDF.type, BO.AiDescription))
        self.assertEqual(len(nodes), 3)  # @Briefest is empty in the fixture
        record = parse(document(zorin())).records[0]
        brief = self.values(graph, "Brief")
        self.assertEqual(brief["aiGenerated"], Literal(True))
        self.assertEqual(brief["aiModel"], Literal("Claude 3 Opus"))
        self.assertEqual(brief["generatedOn"], Literal("April 2024"))
        self.assertEqual(brief["descriptionText"], Literal("Short note"))
        self.assertEqual(brief["describes"], entity_node(record))
        self.assertEqual(brief["source"], source_iri(pin_for(document(zorin(), preamble=PREAMBLE_WITH_NOTES))))
        self.assertEqual(self.values(graph, "Short")["descriptionText"], Literal("One sentence."))
        self.assertEqual(self.values(graph, "Article")["descriptionText"], Literal("A paragraph."))

    def test_the_node_name_is_stable_and_keyed_by_the_tag_and_the_field(self):
        graph = self.graph(document(zorin()))
        record = parse(document(zorin())).records[0]
        nodes = set(graph.subjects(RDF.type, BO.AiDescription))
        self.assertEqual(nodes, {description_node(record, f) for f in ("Brief", "Short", "Article")})
        self.assertEqual(len({str(n) for n in nodes}), 3)

    def test_without_a_stated_model_and_date_both_are_unknown(self):
        graph = self.graph(document(zorin()))
        for field in ("Brief", "Short", "Article"):
            values = self.values(graph, field)
            self.assertEqual((values["aiModel"], values["generatedOn"]), (Literal("unknown"), Literal("unknown")))

    def test_briefest_is_unknown_even_when_the_header_states_the_others(self):
        record = zorin()
        record[record.index("@Briefest= ")] = "@Briefest= From Tribe"
        graph = self.graph(document(record, preamble=PREAMBLE_WITH_NOTES))
        values = self.values(graph, "Briefest")
        self.assertEqual(values["descriptionText"], Literal("From Tribe"))
        self.assertEqual((values["aiModel"], values["generatedOn"]), (Literal("unknown"), Literal("unknown")))
        self.assertEqual(self.values(graph, "Brief")["aiModel"], Literal("Claude 3 Opus"))

    def test_the_order_of_the_field_lines_does_not_change_the_triples(self):
        forward, backward = zorin(), zorin()
        fields = [line for line in forward if line.startswith("@")]
        start = forward.index(fields[0])
        backward[start : start + len(fields)] = reversed(fields)
        self.assertEqual(set(self.graph(document(forward))), set(self.graph(document(backward))))

    def test_empty_fields_are_counted_and_the_counts_reconcile(self):
        made = self.convert(document(zorin(), ["PLACE", place(), form(unique="Oreb@Gen.1.1", refs="Gen.1.1")]))
        rows = {item.reason: item.text for item in made.skipped if item.line is None and item.tag is None}
        self.assertEqual(rows["TIPNR AI description fields left out: @Briefest is empty"], "1")
        self.assertEqual(
            (
                rows["TIPNR AI description fields read"],
                rows["TIPNR AI description fields written"],
                rows["TIPNR AI description fields left out"],
            ),
            ("4", "3", "1"),  # the place has no description lines at all, so it reads none
        )

    def test_the_planned_for_wi_022_line_is_gone(self):
        made = self.convert(document(zorin()))
        self.assertFalse(any("WI-022" in item.reason for item in made.skipped))
        self.assertTrue(any("@Ambiguity" in item.reason for item in made.skipped))

    def test_a_file_without_description_lines_writes_no_description_shard(self):
        text = document(["PERSON(s)", zorin()[1], zorin()[2]])
        self.assertNotIn("description", {k for k, g in self.convert(text).kinds.items() if len(g)})

    def test_the_description_shard_is_the_only_difference_from_a_file_without_the_fields(self):
        with_fields = document(zorin(), preamble=PREAMBLE_WITH_NOTES)
        record = [line for line in zorin() if not line.startswith("@")]
        without = document(record, preamble=PREAMBLE_WITH_NOTES)
        outputs = []
        for text in (with_fields, without):
            made = self.convert(text)
            kinds = {name: graph for name, graph in made.kinds.items() if len(graph)}
            kinds["source"] = Graph()
            folder = tempfile.TemporaryDirectory()
            self.addCleanup(folder.cleanup)
            write_shards(Path(folder.name), "tipnr", kinds)
            outputs.append(folder_bytes(Path(folder.name)))
        extra = set(outputs[0]) - set(outputs[1])
        self.assertEqual(extra, {"tipnr/description-0001.ttl"})
        for name in outputs[1]:
            self.assertEqual(outputs[0][name], outputs[1][name], name)

    def test_the_description_shard_conforms_to_the_closed_shape_and_odd_tags_get_valid_unique_names(self):
        odd = [
            "PERSON(s)",
            person("Odd/Name x@Gen.2.2=H9003"),
            form(unique="Odd/Name x@Gen.2.2", refs="Gen.2.2"),
            *FIELDS,
        ]
        text = document(zorin(), odd, preamble=PREAMBLE_WITH_NOTES)
        made = self.convert(text)
        graph = made.kinds["description"]
        nodes = sorted(graph.subjects(RDF.type, BO.AiDescription))
        self.assertEqual(len(nodes), 6)
        self.assertEqual(len({str(n) for n in nodes}), 6)
        for node in nodes:
            local = str(node).removeprefix(f"{BASE}id/description/")
            self.assertNotIn(" ", local)
            self.assertEqual(local.count("/"), 1)  # the tag has none left: only the separator before the field
            self.assertRegex(local, r"^[A-Za-z0-9%._~=\-]+/(Brief|Short|Article|Briefest)$")
        self.assertTrue(any("Odd%2FName%20x%40Gen.2.2" in str(n) for n in nodes))
        data = Graph()
        for path in sorted(ONTOLOGY.glob("*.ttl")):
            data.parse(path, format="turtle")
        for part in made.kinds.values():
            data += part
        add_source(data, pin_for(text))
        shapes = Graph().parse(ONTOLOGY / "shapes" / "entities.ttl", format="turtle")
        conforms, _, report = validate(data, shacl_graph=shapes, inference="none")
        self.assertTrue(conforms, report)

    def test_the_change_note_of_the_tipnr_source_says_the_description_shard_is_ai_written(self):
        note = load_pins()["tipnr"].change_note
        self.assertIn("AI-written", note)
        self.assertIn("description shard", note)


if __name__ == "__main__":
    unittest.main()
