"""Write the model's saved suggestions as `ai-suggested` name-match claims in their own shard (FR-022, adr-028).

The converter reads the two pinned files, finds the headings with several TIPNR candidates exactly as the
disambiguation command does, and reads the answer saved for each (`python -m bible_ontology.disambiguate`).
It never calls the model. A picked candidate becomes one claim, marked AI-generated, with the model, the date
and the reason. Every ambiguous heading that gives no claim is listed in the report with the reason.
"""

import json
from collections.abc import Mapping
from pathlib import Path

from rdflib import Graph

from bible_ontology.claims import add_suggested_match
from bible_ontology.disambiguate import CACHE, MODEL, Job, jobs_from, saved_path
from bible_ontology.name_match import Item, add_ends, find_matches
from bible_ontology.nave import parse as parse_nave
from bible_ontology.nave import read_patch
from bible_ontology.pins import Source
from bible_ontology.progress import track
from bible_ontology.report import Converted, reconcile
from bible_ontology.tipnr import Parsed as TipnrParsed
from bible_ontology.tipnr import parse as parse_tipnr
from bible_ontology.tipnr_import import entity_node

NOT_ASKED = "not suggested: no saved answer"
STALE = "not suggested: the saved answer is for other candidates"
NO_DATE = "not suggested: the saved answer has no date"
REJECTED = "not suggested: the answer was refused"
NONE_FIT = "not suggested: the model picked no candidate"


def _read(folder: Path, job: Job) -> tuple[dict | None, str | None]:
    """The saved answer of a heading, or the reason it cannot be used."""
    path = saved_path(folder, job.heading)
    if not path.is_file():
        return None, NOT_ASKED
    saved = json.loads(path.read_text(encoding="utf-8"))
    if saved.get("heading") != job.heading or saved.get("tags") != dict(job.tags):
        return None, STALE
    if "rejected" in saved:
        return None, f"{REJECTED}: {saved['rejected']}"
    if not saved.get("date"):
        return None, NO_DATE
    return saved, None


def convert(paths: Mapping[str, Path], source: Source, answers: Path = CACHE, model: str = MODEL) -> Converted:
    """Turn the saved answers of `answers/<model>` into suggestion claims; list what gives none."""
    nave = parse_nave(paths["NavesTopicalDictionary.csv"].read_text(encoding="utf-8"), patches=[read_patch()])
    tipnr: TipnrParsed = parse_tipnr(paths["tipnr.txt"].read_text(encoding="utf-8"))
    matches, _ = find_matches(nave, tipnr)
    jobs = jobs_from(matches, nave)
    by_heading = {match.heading: match for match in matches}
    first = {}
    for line in nave.lines:
        first.setdefault(line.heading, line.row)
    claims, ends = Graph(), Graph()
    items: list[Item] = []
    suggested = 0
    for job in track(jobs, "[1/4] name-match-ai: write suggestions", "heading"):
        saved, why = _read(answers / model, job)
        if saved is None:
            items.append(Item(first[job.heading], job.heading, why or NOT_ASKED, ""))
            continue
        picks = saved["picks"]
        if not picks:
            items.append(Item(first[job.heading], job.heading, NONE_FIT, saved["reason"]))
            continue
        candidates = {f"c{n}": c for n, c in enumerate(by_heading[job.heading].candidates, 1)}
        topic = add_ends(ends, job.heading, *(candidates[key].record for key in picks))
        for key in picks:
            add_suggested_match(
                claims,
                source,
                topic,
                entity_node(candidates[key].record),
                candidate_count=len(candidates),
                model=saved["model"],
                date=saved["date"],
                reason=saved["reason"],
            )
        suggested += 1
    counts = reconcile(
        "ambiguous headings",
        read=len(jobs),
        written=suggested,
        left_out=sum(item.reason.startswith("not suggested") for item in items),
    )
    kinds = {"match": claims, "endpoint": ends} if suggested else {}
    return Converted(kinds, [*items, *counts])
