"""TASK-047: read the TIPNR file into records, and report what cannot be read (FR-007, FR-014)."""

import unittest
from decimal import Decimal

from bible_ontology.tipnr import Problem, Ref, Relation, parse

DASH = "\u2013"  # TIPNR starts every sub-record line with an en dash
ALEPH = "\u05d0"


def row(*columns: str) -> str:
    return "\t".join(columns)


def strong(number="H9001", original=ALEPH) -> str:
    return f"{number}\u00ab{number}={original}"


def person(
    tag="Zorin@Gen.1.1-Exo=H9001", *, kind="Male", parents="", siblings="", partners="", offspring="", tribe=">"
):
    return row(tag, "A man of the patriarchs", parents, siblings, partners, offspring, tribe, "#summary", kind)


def place(tag="Oreb@Gen.1.1=H9002", link="https://www.google.com/maps/@33.5,36.2,14z"):
    return row(tag, "Oreb", "", "", link, "https://x/@33.5,36.2", ">", "#summary", "Place")


def form(significance="Named", unique="Zorin@Gen.1.1-Exo", dstrong=None, translated="Zorin", refs="Gen.1.1"):
    return row(f"{DASH} {significance}", unique, dstrong or strong(), translated, refs)


FIELDS = ["@Briefest= ", "@Brief= Short note", "@Short= One sentence.", "@Article= A paragraph.", "@Ambiguity="]


def document(*records: list[str], preamble=("licence text", "")) -> str:
    """A preamble, one template record as in the real file, then the records given."""
    lines = [*preamble, "$==========PERSON(s)", row("UnifiedName=uStrong", "Description"), "free documentation line"]
    for record in records:
        lines.append("$========== " + record[0])
        lines.extend(record[1:])
    return "\n".join(lines) + "\n"


def zorin(**kwargs) -> list[str]:
    refs = "Gen.1.1; Gen.1.2a; Gen.1.2b; Exo.3.4"
    total = row(f"{DASH} Total", "Zorin", "Zorin", "H9001", "Gen.1.1; 2ff", "4")
    return ["PERSON(s)", person(**kwargs), form(refs=refs), total, *FIELDS]


def only_form(line: str):
    parsed = parse(document(["PERSON(s)", person(), line]))
    return parsed, parsed.records[0].forms


class RecordTest(unittest.TestCase):
    def test_a_person_record_is_read_with_its_columns(self):
        parsed = parse(
            document(
                zorin(
                    parents="Adam@Gen.1.1-Gen(?) + Eve@Gen.1.2-Gen",
                    siblings="Brin@Gen.2.1-Gen, Cal@Gen.2.2-Gen(?)",
                    partners="Dara@Gen.3.1-Gen",
                    offspring="Elm@Gen.4.1-Gen(d), Fay@Gen.4.2-Gen",
                    tribe="Tribe of Judah(?)",
                )
            )
        )
        self.assertEqual(parsed.problems, ())
        (record,) = parsed.records
        self.assertEqual(record.tag, "Zorin@Gen.1.1-Exo")
        self.assertEqual(record.ustrong, "H9001")
        self.assertEqual(record.section, "PERSON(s)")
        self.assertEqual(record.kind, "Male")
        self.assertEqual(record.description, "A man of the patriarchs")
        self.assertEqual(record.parents, (Relation("Adam@Gen.1.1-Gen", "?"), Relation("Eve@Gen.1.2-Gen", None)))
        self.assertEqual(record.siblings, (Relation("Brin@Gen.2.1-Gen", None), Relation("Cal@Gen.2.2-Gen", "?")))
        self.assertEqual(record.partners, (Relation("Dara@Gen.3.1-Gen", None),))
        self.assertEqual(record.offspring, (Relation("Elm@Gen.4.1-Gen", "d"), Relation("Fay@Gen.4.2-Gen", None)))
        self.assertEqual(record.tribe, "Tribe of Judah(?)")

    def test_an_empty_parent_slot_and_an_empty_tribe_are_nothing(self):
        (record,) = parse(document(zorin(parents=" + ", tribe=">"))).records
        self.assertEqual(record.parents, ())
        self.assertIsNone(record.tribe)

    def test_every_marker_the_source_uses_is_kept_as_written(self):
        (record,) = parse(document(zorin(offspring="A@Gen.1.1-(a), B@Gen.1.1-(d?), C@Gen.1.1-(f)"))).records
        self.assertEqual([r.marker for r in record.offspring], ["a", "d?", "f"])

    def test_an_unknown_marker_is_reported_and_the_link_is_not_kept(self):
        parsed = parse(document(zorin(offspring="A@Gen.1.1-(x), B@Gen.1.1-")))
        (record,) = parsed.records
        self.assertEqual([r.tag for r in record.offspring], ["B@Gen.1.1-"])
        (problem,) = parsed.problems
        self.assertIn("marker", problem.reason)
        self.assertEqual(problem.tag, "Zorin@Gen.1.1-Exo")

    def test_the_description_fields_are_kept_by_name(self):
        (record,) = parse(document(zorin())).records
        self.assertEqual(record.fields["@Brief"], "Short note")
        self.assertEqual(record.fields["@Briefest"], "")
        self.assertEqual(set(record.fields), {"@Briefest", "@Brief", "@Short", "@Article", "@Ambiguity"})

    def test_a_field_line_may_start_with_a_space(self):
        record = zorin()
        record[4] = " @Briefest= Associated with  Bethlehem"
        parsed = parse(document(record))
        self.assertEqual(parsed.problems, ())
        self.assertEqual(parsed.records[0].fields["@Briefest"], "Associated with  Bethlehem")

    def test_a_place_record_reads_its_map_link(self):
        link = "https://www.google.com/maps/@33.545097,36.224661,14z"
        parsed = parse(document(["PLACE", place(link=link), form("Named", "Oreb@Gen.1.1", strong("H9002"), "Oreb")]))
        (record,) = parsed.records
        self.assertEqual((record.latitude, record.longitude), (Decimal("33.545097"), Decimal("36.224661")))
        self.assertEqual(record.columns[1], "Oreb")
        self.assertEqual(parsed.problems, ())

    def test_a_place_without_a_usable_coordinate_is_reported(self):
        for link in ("https://www.google.com/maps/@,14z", "https://www.google.com/maps/@31.5,14z", ""):
            with self.subTest(link=link):
                parsed = parse(document(["PLACE", place(link=link)]))
                (record,) = parsed.records
                self.assertEqual((record.latitude, record.longitude), (None, None))
                self.assertIn("coordinate", parsed.problems[0].reason)

    def test_a_coordinate_may_have_a_space_after_the_comma_and_be_negative(self):
        link = "https://www.google.com/maps/@-12.5, 36.25,14z"
        (record,) = parse(document(["PLACE", place(link=link)])).records
        self.assertEqual((record.latitude, record.longitude), (Decimal("-12.5"), Decimal("36.25")))

    def test_the_other_sections_are_read(self):
        language = row("Latin@Luk.23.38-Jhn=G4515", "A language", "", "", "", "", ">", "#s", "Language")
        month = row("Ziv@1Ki.6.1-=H2099", "A month", "", "", "", "", ">", "#s", "Time")
        mixed = row(
            "Etam@1Ch.4.3-=H5862H", "Etam", "Zorin@Gen.1.1 +", "", "https://x/@1.5,2.5,14z", "", ">", "#s", "Place"
        )
        parsed = parse(document(["EXCLUDED OTHER", language], ["OTHER", month], ["PLACE+PERSON", mixed]))
        self.assertEqual(
            [(r.section, r.kind) for r in parsed.records],
            [("EXCLUDED OTHER", "Language"), ("OTHER", "Time"), ("PLACE+PERSON", "Place")],
        )
        self.assertEqual(parsed.records[2].latitude, Decimal("1.5"))
        self.assertEqual(parsed.records[2].parents, ())


class FormTest(unittest.TestCase):
    def test_a_form_is_read_and_the_total_line_is_not_a_form(self):
        (record,) = parse(document(zorin())).records
        (named,) = record.forms
        self.assertEqual(named.significance, "Named")
        self.assertEqual(named.unique_name, "Zorin@Gen.1.1-Exo")
        self.assertEqual(named.dstrong, "H9001")
        self.assertEqual(named.estrong, "H9001")
        self.assertEqual(named.original, ALEPH)
        self.assertEqual(named.translated, "Zorin")

    def test_a_verse_named_twice_counts_once_and_order_is_the_sources(self):
        (named,) = parse(document(zorin())).records[0].forms
        self.assertEqual(named.refs, (Ref("Gen", 1, 1), Ref("Gen", 1, 2), Ref("Exo", 3, 4)))

    def test_a_missing_original_text_is_none_and_so_is_a_bare_placeholder(self):
        _, (named,) = only_form(form("Mentioned", "Zorin@Gen.1.1", "H0802J=.", "[ ]"))
        self.assertIsNone(named.original)
        self.assertIsNone(named.translated)
        self.assertIsNone(named.estrong)
        self.assertEqual(named.dstrong, "H0802J")

    def test_a_translation_naming_several_bibles_is_kept_whole(self):
        text = "Latin =KJV,TR; [ ] =ESV,NIV,NA"
        _, (named,) = only_form(form(translated=text))
        self.assertEqual(named.translated, text)

    def test_the_alternative_name_stays_in_the_unique_name(self):
        _, (named,) = only_form(form(unique="Alt|Zorin@Gen.1.1-Exo"))
        self.assertEqual(named.unique_name, "Alt|Zorin@Gen.1.1-Exo")

    def test_verses_after_a_comma_share_the_chapter_or_name_their_own(self):
        _, (named,) = only_form(form(refs="Num.13.8,16; Exo.1.13, Exo.1.19"))
        self.assertEqual(named.refs, (Ref("Num", 13, 8), Ref("Num", 13, 16), Ref("Exo", 1, 13), Ref("Exo", 1, 19)))

    def test_septuagint_references_etc_and_malformed_ones_are_reported_not_kept(self):
        parsed, (named,) = only_form(form(refs="Gen.1.1; LXX.Gen.46.20; etc; Gen.x.1; Exo.2.3"))
        self.assertEqual(named.refs, (Ref("Gen", 1, 1), Ref("Exo", 2, 3)))
        self.assertEqual(sorted(p.text for p in parsed.problems), ["Gen.x.1", "LXX.Gen.46.20", "etc"])
        self.assertTrue(all(p.tag == "Zorin@Gen.1.1-Exo" and "reference" in p.reason for p in parsed.problems))
        septuagint = [p for p in parsed.problems if "Septuagint" in p.reason]
        self.assertEqual([p.text for p in septuagint], ["LXX.Gen.46.20"])

    def test_a_form_whose_strong_column_cannot_be_read_is_dropped_with_a_report(self):
        parsed, forms = only_form(form(dstrong="not a strong"))
        self.assertEqual(forms, ())
        self.assertIn("form", parsed.problems[0].reason)

    def test_a_form_line_with_too_few_columns_is_reported(self):
        parsed, forms = only_form(row(f"{DASH} Named", "Z@Gen.1.1"))
        self.assertEqual(forms, ())
        self.assertEqual(len(parsed.problems), 1)

    def test_extra_columns_are_reported_and_the_first_five_are_still_read(self):
        parsed, forms = only_form(form() + "\tstray")
        self.assertEqual(len(forms), 1)
        self.assertIn("columns", parsed.problems[0].reason)


class FileTest(unittest.TestCase):
    def test_the_preamble_and_template_records_are_not_records_or_problems(self):
        parsed = parse(document(zorin()))
        self.assertEqual(len(parsed.records), 1)
        self.assertEqual(parsed.problems, ())

    def test_a_byte_order_mark_and_windows_line_ends_are_accepted(self):
        parsed = parse("\ufeff" + document(zorin()).replace("\n", "\r\n"))
        self.assertEqual([r.tag for r in parsed.records], ["Zorin@Gen.1.1-Exo"])
        self.assertEqual(parsed.problems, ())

    def test_trailing_notes_are_reported_in_runs_and_are_not_records(self):
        notes = ["", "MERGED: a", "REMOVED: b", "", "$", "(c) notes", "private"]
        parsed = parse(document(zorin()) + "\n".join(notes) + "\n")
        self.assertEqual(len(parsed.records), 1)
        self.assertEqual([p.text for p in parsed.problems], ["MERGED: a\nREMOVED: b", "(c) notes\nprivate"])
        self.assertTrue(all("not read" in p.reason for p in parsed.problems))

    def test_nothing_after_the_end_marker_is_taken_for_a_record(self):
        text = document(zorin()) + "$\n$========== PERSON(s)\n" + person("Late@Gen.1.1=H9003") + "\n"
        parsed = parse(text)
        self.assertEqual([r.tag for r in parsed.records], ["Zorin@Gen.1.1-Exo"])
        self.assertEqual(len(parsed.problems), 1)

    def test_an_unknown_section_is_reported_and_its_lines_are_not_records(self):
        parsed = parse(document(zorin(), ["NEW KIND", person("Other@Gen.1.1=H9004")]))
        self.assertEqual([r.tag for r in parsed.records], ["Zorin@Gen.1.1-Exo"])
        self.assertTrue(any("section" in p.reason for p in parsed.problems))

    def test_a_record_whose_first_column_is_not_a_tag_is_reported_and_skipped(self):
        parsed = parse(document(["PERSON(s)", person("no tag here")]))
        self.assertEqual(parsed.records, ())
        self.assertIn("tag", parsed.problems[0].reason)

    def test_a_tag_seen_twice_keeps_the_first_and_reports_the_second(self):
        parsed = parse(document(zorin(), zorin()))
        self.assertEqual(len(parsed.records), 1)
        self.assertIn("twice", parsed.problems[0].reason)

    def test_a_line_that_means_nothing_in_a_record_is_reported_with_its_number(self):
        record = zorin()
        record.insert(3, "stray words")
        parsed = parse(document(record))
        (problem,) = parsed.problems
        self.assertIsInstance(problem, Problem)
        self.assertEqual(problem.text, "stray words")
        self.assertEqual(problem.line, 9)

    def test_a_head_with_extra_columns_is_reported_and_the_nine_are_read(self):
        parsed = parse(document(["PERSON(s)", person("Wide@Gen.1.1=H9005") + "\tESV name\tlink\tRefs"]))
        self.assertEqual(len(parsed.records), 1)
        self.assertIn("columns", parsed.problems[0].reason)

    def test_empty_trailing_columns_are_not_extra(self):
        parsed = parse(document(["PERSON(s)", person("Wide@Gen.1.1=H9005") + "\t\t\t"]))
        self.assertEqual(parsed.problems, ())

    def test_a_head_with_too_few_columns_is_reported_and_skipped(self):
        parsed = parse(document(["PERSON(s)", row("Short@Gen.1.1=H9006", "only two")]))
        self.assertEqual(parsed.records, ())
        self.assertIn("columns", parsed.problems[0].reason)


if __name__ == "__main__":
    unittest.main()
