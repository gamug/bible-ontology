"""Run one converter on its invented fixture in this process, for the subprocess tests of TASK-108 (FR-016).

Usage: python determinism_runner.py <converter> <out folder>. The fixture inputs and the saved answers of the two AI
converters are built in a fresh temporary folder, the converter runs through `convert.main` with the same options as its
own test, and nothing is written but the output folder. The parent test starts this under different `PYTHONHASHSEED`
values and working folders and compares every byte of the output folder. No network is used and no `.env` is read.
"""

import hashlib
import io
import json
import os
import sys
import tempfile
import zipfile
from contextlib import ExitStack, redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from geo_text import ancient, modern, resolution, sources
from openbible_text import table as cross_table
from test_name_match_convert import PATCH as NAME_PATCH
from test_name_match_convert import RECORDS as NAME_RECORDS
from test_name_match_convert import entries as name_entries
from test_nave_convert import PATCH as NAVE_PATCH
from test_nave_convert import entries as nave_entries
from test_place_match import PLACES
from test_place_match import RECORDS as PLACE_RECORDS
from test_place_match_ai import PLACES as AI_PLACES
from test_place_match_ai import RECORDS as AI_PLACE_RECORDS
from test_place_match_ai import SALEM
from test_suggestions import NAVE_TEXT as AI_NAVE
from test_suggestions import PATCH as AI_PATCH
from test_suggestions import RECORDS as AI_RECORDS
from test_suggestions import TAGS
from tipnr_text import document as tipnr_document
from tipnr_text import form, person, place, zorin
from topic_text import table as topic_table
from tvtms_text import FOUR
from tvtms_text import document as tvtms_document
from tvtms_text import row as tvtms_row
from tvtms_text import section as tvtms_section

from bible_ontology import convert as convert_module
from bible_ontology.disambiguate import MODEL, saved_path
from bible_ontology.openbible import MEMBER as CROSS_MEMBER
from bible_ontology.pins import InputFile, Source
from bible_ontology.place_match_ai import convert as place_match_ai
from bible_ontology.suggestions import convert as name_match_ai
from bible_ontology.topic_scores import MEMBER as TOPIC_MEMBER

TIPNR_FILE = "tipnr.txt"
NAVE_FILE = "NavesTopicalDictionary.csv"
GEO_TIPNR = tipnr_document(["PLACE", place("Oreb@Gen.1.1=H9002")])


def _zip(member: str, text: str) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zipped:
        zipped.writestr(member, text)
    return buffer.getvalue()


def _inputs(name: str) -> dict[str, bytes]:
    """The pinned input files of a converter, by name, as invented data."""
    text = {
        "tipnr": lambda: {
            TIPNR_FILE: tipnr_document(
                zorin(),
                ["PLACE", place(), form(unique="Oreb@Gen.1.1", dstrong=None, translated="Oreb", refs="Gen.1.1")],
                ["PERSON(s)", person(), form(refs="Gen.1.2; Exo.3.4")],
            )
        },
        "nave": lambda: {NAVE_FILE: nave_entries(("NEBO", "-A mountain DEU 34:1"), ("ABEL", "-A son GEN 4:1, 2"))},
        "tvtms": lambda: {
            "tvtms.txt": tvtms_document(
                tvtms_section("Gen.2:1", FOUR, tvtms_row("OneToOne", "Gen.2:1", "Gen.2:2", "Absent", "Gen.2:1"))
            )
        },
        "geocoding": lambda: {
            "ancient.jsonl": ancient("a1", (500, [resolution()]), tipnr="Oreb@Gen.1.1")
            + ancient("a2", (300, [resolution()])),
            "modern.jsonl": modern(("m1", "wikidata")),
            "source.jsonl": sources(),
        },
        "name-match": lambda: {
            TIPNR_FILE: tipnr_document(*NAME_RECORDS),
            NAVE_FILE: name_entries(("ABDON", "-A judge"), ("AARON", "-A priest"), ("ZEAL", "-A")),
        },
        "name-match-ai": lambda: {TIPNR_FILE: tipnr_document(*AI_RECORDS), NAVE_FILE: AI_NAVE},
        "place-match": lambda: {
            TIPNR_FILE: tipnr_document(*PLACE_RECORDS),
            "ancient.jsonl": "".join(PLACES),
            "modern.jsonl": modern(),
            "source.jsonl": sources(),
        },
        "place-match-ai": lambda: {
            TIPNR_FILE: tipnr_document(*AI_PLACE_RECORDS),
            "ancient.jsonl": "".join(AI_PLACES),
            "modern.jsonl": modern(),
            "source.jsonl": sources(),
        },
    }
    if name == "cross-references":
        return {
            "cross-references.zip": _zip(
                CROSS_MEMBER, cross_table(("Gen.1.1", "Exod.3.4", 12), ("Gen.1.5", "Gen.1.30-Gen.2.4", 11))
            )
        }
    if name == "topic-scores":
        return {
            "topic-scores.zip": _zip(
                TOPIC_MEMBER, topic_table(("faith", "Gen.1.1", 7), ("hope", "Gen.1.30-Gen.2.4", 2))
            )
        }
    return {file: body.encode("utf-8") for file, body in text[name]().items()}


def _answers(name: str, folder: Path) -> None:
    """The saved answers of an AI converter, with the same picks every time."""
    if name == "name-match-ai":
        for heading, picks in (("ABDON", ["c1", "c2"]), ("ABDI", [])):
            saved = {"heading": heading, "model": MODEL, "date": "2026-12-22", "tags": TAGS[heading], "raw": "{}"}
            saved.update(picks=picks, reason="Because.")
            target = saved_path(folder / MODEL, heading)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps(saved), encoding="utf-8")
    if name == "place-match-ai":
        for place_id, picks in (("g2", ["c1", "c3"]), ("g6", None)):
            saved = {"heading": f"Name {place_id}", "place": place_id, "model": MODEL, "date": "2026-12-22"}
            saved.update(tags=SALEM, raw="{}")
            saved.update(picks=picks, reason="Because.") if picks is not None else saved.update(rejected="no")
            target = saved_path(folder / MODEL / "places", place_id)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps(saved), encoding="utf-8")


def run(name: str, out: Path) -> int:
    with tempfile.TemporaryDirectory() as work_name, ExitStack() as stack:
        work = Path(work_name)
        cache, answers = work / "cache", work / "answers"
        files = _inputs(name)
        folder = cache / name
        folder.mkdir(parents=True)
        for file, data in files.items():
            (folder / file).write_bytes(data)
        pin = Source(
            name,
            "Invented",
            "abc",
            "CC BY 4.0",
            "Credit",
            "https://example.org",
            "Changed.",
            tuple(InputFile(f, f"https://example.org/{f}", hashlib.sha256(d).hexdigest()) for f, d in files.items()),
        )
        _answers(name, answers)
        converters = {}
        for target, patch in (
            ("bible_ontology.nave_import.read_patch", NAVE_PATCH),
            ("bible_ontology.name_match.read_patch", NAME_PATCH if name == "name-match" else AI_PATCH),
            ("bible_ontology.suggestions.read_patch", AI_PATCH),
        ):
            stack.enter_context(mock.patch(target, return_value=patch))
        stack.enter_context(mock.patch("bible_ontology.geocoding_import.pinned_tipnr", return_value=GEO_TIPNR))
        if name == "name-match-ai":
            converters[name] = lambda p, s: name_match_ai(p, s, answers)
        if name == "place-match-ai":
            converters[name] = lambda p, s: place_match_ai(p, s, answers)
        stack.enter_context(mock.patch.dict(convert_module.CONVERTERS, converters))
        argv = [name, "--out", str(out), "--cache", str(cache), "--jobs", "1"]
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            return convert_module.main(argv, pins={name: pin})


if __name__ == "__main__":
    if {"LLM_API_KEY", "HF_TOKEN"} & set(os.environ):
        sys.exit("a secret reached the determinism child process")
    sys.exit(run(sys.argv[1], Path(sys.argv[2])))
