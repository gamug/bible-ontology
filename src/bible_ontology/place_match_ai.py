"""Write the model's saved place answers as `ai-suggested` place-match claims in their own shard (FR-023, adr-030).

The converter reads the pinned TIPNR and geocoding files, finds the places that the disambiguation asked about
exactly as `place_jobs` does (group A: a tag and several same-name candidates; group B: no same-name candidate or no
tag), and reads the answer saved for each (`python -m bible_ontology.disambiguate --places`). It never calls the
model, Wikidata or the network. A pick becomes one claim, marked AI-generated, with the model, the date and the
reason; the candidate count is the number of candidates the model was shown. Every place that gives no claim is
listed in the report with the reason, and so is every place with picks.
"""

import json
from collections.abc import Mapping
from pathlib import Path

from rdflib import Graph

from bible_ontology.claims import add_suggested_place_match
from bible_ontology.disambiguate import CACHE, MODEL
from bible_ontology.geocoding import FILES
from bible_ontology.geocoding import parse as parse_geocoding
from bible_ontology.name_match import Item
from bible_ontology.pins import Source
from bible_ontology.place_jobs import NO_CANDIDATE, saved_path
from bible_ontology.place_match import PLACE_SECTIONS, add_end, name_of, unjoined_by_name
from bible_ontology.progress import track
from bible_ontology.report import Converted, Count, reconcile
from bible_ontology.tipnr import parse as parse_tipnr

NOT_ASKED = "not suggested: no saved answer"
STALE = "not suggested: the saved answer is for other candidates"
DAMAGED = "not suggested: the saved answer is damaged"
NO_DATE = "not suggested: the saved answer has no date"
REJECTED = "not suggested: the answer was refused"
NONE_FIT = "not suggested: the model picked no candidate"
NOT_CANDIDATE = "not suggested: the pick is not one of the candidates"
NOT_TIPNR = "not suggested: the picked tag is not a TIPNR place"
SUGGESTED = "suggested"
NO_CANDIDATE_REASON = "no candidate: no TIPNR place has the name of this place or its Wikidata entity"


def _text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _read(path: Path, place_id: str, tags: Mapping[str, str] | None) -> tuple[dict | None, str | None]:
    """The saved answer of a place, or the reason it cannot be used; `tags` are the candidates when they are known.

    Any file that is not an answer in the saved layout is reported as damaged; this never raises.
    """
    if not path.is_file():
        return None, NOT_ASKED
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return None, DAMAGED
    if not isinstance(saved, dict):
        return None, DAMAGED
    shown = saved.get("tags")
    if not isinstance(shown, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in shown.items()):
        return None, DAMAGED
    if saved.get("place") != place_id or (tags is not None and shown != tags):
        return None, STALE
    if "rejected" in saved:
        return None, f"{REJECTED}: {saved['rejected']}"
    picks = saved.get("picks")
    if not isinstance(picks, list) or not all(isinstance(pick, str) for pick in picks):
        return None, DAMAGED
    if (
        not _text(saved.get("model"))
        or not isinstance(saved.get("reason"), str)
        or (picks and not _text(saved["reason"]))
    ):
        return None, DAMAGED
    if not saved.get("date"):
        return None, NO_DATE
    if not _text(saved["date"]):
        return None, DAMAGED
    return saved, None


def _no_candidate(answers: Path, model: str) -> dict[str, str]:
    try:
        listed = json.loads((answers / model / NO_CANDIDATE).read_text(encoding="utf-8"))
        return {entry["place"]: entry["name"] for entry in listed}
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        return {}


def convert(paths: Mapping[str, Path], source: Source, answers: Path = CACHE, model: str = MODEL) -> Converted:
    """Turn the saved answers of `answers/<model>/places` into suggestion claims; list what gives none."""
    geocoding = parse_geocoding(*(paths[name].read_text(encoding="utf-8") for name in FILES))
    tipnr = parse_tipnr(paths["tipnr.txt"].read_text(encoding="utf-8"))
    records = {r.tag: r for r in tipnr.records if r.section in PLACE_SECTIONS}
    joined, unjoined = unjoined_by_name(geocoding, tipnr)
    listed = _no_candidate(answers, model)
    folder = answers / model / "places"
    claims, ends = Graph(), Graph()
    items: list[Item] = []
    asked = written = no_candidate = 0
    for place_id in track(sorted(geocoding.places), "[1/4] place-match-ai: write suggestions", "place"):
        tag = geocoding.places[place_id]
        if tag in joined:
            continue
        found = unjoined.get(name_of(tag), []) if tag else []
        if len(found) == 1:
            continue  # the same-name converter writes this one
        asked += 1
        saved, why = _read(
            saved_path(folder, place_id), place_id, {f"c{n}": r.tag for n, r in enumerate(found, 1)} or None
        )
        if saved is None:
            if why == NOT_ASKED and place_id in listed:
                no_candidate += 1
                items.append(Item(None, place_id, NO_CANDIDATE_REASON, listed[place_id]))
            else:
                items.append(Item(None, place_id, why or NOT_ASKED, ""))
            continue
        shown = saved["tags"]
        picks = list(dict.fromkeys(saved["picks"]))
        if not picks:
            items.append(Item(None, place_id, NONE_FIT, saved.get("reason", "")))
            continue
        if any(pick not in shown for pick in picks):
            items.append(Item(None, place_id, NOT_CANDIDATE, "; ".join(map(str, picks))))
            continue
        if any(shown[pick] not in records for pick in picks):
            items.append(Item(None, place_id, NOT_TIPNR, "; ".join(shown[pick] for pick in picks)))
            continue
        for pick in picks:
            add_suggested_place_match(
                claims,
                source,
                place_id,
                add_end(ends, records[shown[pick]]),
                candidate_count=len(shown),
                model=saved["model"],
                date=saved["date"],
                reason=saved["reason"],
            )
        written += 1
        items.append(
            Item(None, place_id, f"{SUGGESTED}: {len(picks)} pick(s)", "; ".join(shown[pick] for pick in picks))
        )
    summary = [
        *reconcile("places", read=asked, written=written, left_out=asked - written),
        Count("places with no candidate", str(no_candidate)),
    ]
    kinds = {"match": claims, "endpoint": ends} if written else {}
    return Converted(kinds, [*items, *summary])
