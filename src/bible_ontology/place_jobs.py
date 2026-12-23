"""Ask a model which TIPNR place a geocoded place is, and read its answer (FR-023, adr-030, adr-028).

Two groups of geocoded places are asked about, both left apart by the exact-tag join and by the same-name match
of `place_match`. Group A has a tag and several unjoined TIPNR places of that name: those are the candidates.
Group B has no same-name candidate or no tag: Wikidata is asked for the place (by the Wikidata identifier that
the geocoding data gives, else by a search for the place name), and the candidates are the unjoined TIPNR places
whose name equals the label or an alias of an entity found. A search takes every entity it returns (up to 5, in
the order of the search) and pools their labels and aliases; the question shows the label and description of the
entities that gave a candidate. A place with no candidate is not asked and is listed in `places-no-candidate.json`.

The question holds the place name, its types, at most 10 of its verse references and, for each candidate named c1,
c2, ..., the TIPNR name, kind, section, short descriptions and at most 10 verse references. It never holds a tag,
a coordinate, a Wikidata identifier, a modern-place text or an image. A pick is a labelled suggestion, never
identity (adr-012).
"""

import argparse
import json
import os
import sys
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date as _date
from pathlib import Path

from bible_ontology import disambiguate as d
from bible_ontology import progress, wikidata
from bible_ontology.geocoding import FILES, WIKIDATA_NAME, _linked, _rows, _source_id
from bible_ontology.geocoding import parse as parse_geocoding
from bible_ontology.place_match import name_of, unjoined_by_name
from bible_ontology.progress import track
from bible_ontology.tipnr import Record
from bible_ontology.tipnr import parse as parse_tipnr

FOLDER = "place-match"  # the folder of `.cache/sources` that holds the inputs of the place-match converter
VERSES = 10  # the most verse references sent for one place or one candidate
WIKIDATA_FOLDER = wikidata.CACHE
NO_CANDIDATE = "places-no-candidate.json"

SYSTEM = (
    "You decide which Bible places in a list are the same place as a geocoded place. Reply with JSON only: "
    '{"picks": [candidate ids], "reason": "one short sentence"}. '
    "Pick every candidate that is the same place as the geocoded place (the same place can carry more than one "
    "name or spelling); pick none and give a reason if no candidate fits. Use only the given ids."
)


@dataclass(frozen=True)
class PlaceInfo:
    name: str
    types: tuple[str, ...]
    verses: tuple[str, ...]  # book.chapter.verse, in the file's order
    wikidata: str | None


@dataclass(frozen=True)
class PlaceOption:
    """One candidate as the model sees it."""

    key: str  # c1, c2, ...
    name: str
    kind: str
    section: str
    texts: tuple[str, ...]
    verses: tuple[str, ...]


@dataclass(frozen=True)
class PlaceJob:
    place_id: str
    info: PlaceInfo
    options: tuple[PlaceOption, ...]
    tags: Mapping[str, str]  # candidate id -> TIPNR tag
    wikidata: tuple[tuple[str, str], ...] = ()  # label and description of the entities that gave a candidate


@dataclass(frozen=True)
class Plan:
    infos: dict[str, PlaceInfo]
    unjoined: dict[str, list[Record]]
    group_a: list[str]
    group_b: list[str]
    found_a: dict[str, list[Record]]  # the same-name candidates of each group A place


def collect(sources: Path = d.SOURCES) -> Plan:
    """The places to ask about, from the inputs of the place-match converter."""
    folder = sources / FOLDER
    ancient, modern, source = ((folder / name).read_text(encoding="utf-8") for name in FILES)
    geocoding = parse_geocoding(ancient, modern, source)
    tipnr = parse_tipnr((folder / "tipnr.txt").read_text(encoding="utf-8"))
    joined, unjoined = unjoined_by_name(geocoding, tipnr)
    wikidata_source = _source_id(source, WIKIDATA_NAME)
    infos = {}
    for _, line in _rows(ancient):
        row = json.loads(line)
        if row["id"] in geocoding.places:
            verses = tuple(v["osis"] for v in row.get("verses") or [] if v.get("osis"))
            infos[row["id"]] = PlaceInfo(
                row.get("friendly_id") or row["id"],
                tuple(row.get("types") or ()),
                verses,
                _linked(row, wikidata_source),
            )
    group_a, group_b, found_a = [], [], {}
    for place_id in sorted(geocoding.places):
        tag = geocoding.places[place_id]
        if tag in joined:
            continue
        found = unjoined.get(name_of(tag), []) if tag else []
        if len(found) > 1:
            group_a.append(place_id)
            found_a[place_id] = found
        elif not found:
            group_b.append(place_id)
    return Plan(infos, unjoined, group_a, group_b, found_a)


def _refs(record: Record) -> tuple[str, ...]:
    seen: dict[str, None] = {}
    for form in record.forms:
        for ref in form.refs:
            seen.setdefault(f"{ref.book}.{ref.chapter}.{ref.verse}", None)
    return tuple(seen)[:VERSES]


def _options(records: list[Record]) -> tuple[tuple[PlaceOption, ...], dict[str, str]]:
    options, tags = [], {}
    for number, record in enumerate(records, 1):
        key = f"c{number}"
        name = record.tag.split("@", 1)[0].strip()
        options.append(PlaceOption(key, name, record.kind, record.section, d.option_texts(record), _refs(record)))
        tags[key] = record.tag
    return tuple(options), tags


def _entities(
    info: PlaceInfo, folder: Path, transport: Callable[[str], str], sleep: Callable[[float], None]
) -> tuple[wikidata.Entity, ...]:
    if info.wikidata:
        try:
            return (wikidata.entity(info.wikidata, folder, transport=transport, sleep=sleep),)
        except wikidata.WikidataRefused:
            pass  # the identifier is missing or refused: the search by name is the only way left
        # any other failure (the network, a full disk) is not caught: the run stops and can be resumed
    return wikidata.search(info.name, folder, transport=transport, sleep=sleep)


def job_for(
    plan: Plan,
    place_id: str,
    folder: Path = WIKIDATA_FOLDER,
    transport: Callable[[str], str] = wikidata.fetch,
    sleep: Callable[[float], None] = time.sleep,
) -> PlaceJob | None:
    """The job of a place; None when it has no candidate (group B only)."""
    info = plan.infos[place_id]
    if place_id in plan.group_a:
        options, tags = _options(plan.found_a[place_id])
        return PlaceJob(place_id, info, options, tags)
    try:
        entities = _entities(info, folder, transport, sleep)
    except wikidata.WikidataError as error:
        raise d.RunError(str(error)) from error
    records: dict[str, Record] = {}
    shown = []
    for entity in entities:
        names = {name_of(entity.label), *(name_of(alias) for alias in entity.aliases)}
        gave = False
        for name in sorted(names):
            for record in plan.unjoined.get(name, []):
                gave = gave or record.tag not in records
                records.setdefault(record.tag, record)
        if gave:
            shown.append((entity.label, entity.description))
    if not records:
        return None
    options, tags = _options([records[tag] for tag in sorted(records)])
    return PlaceJob(place_id, info, options, tags, tuple(shown))


def question(job: PlaceJob) -> list[dict[str, str]]:
    """The chat messages for one place; no tag, coordinate, Wikidata identifier, modern text or image."""
    info = job.info
    parts = [f"Place: {d.scrub(info.name)}", f"Types: {', '.join(d.scrub(t) for t in info.types)}"]
    parts.append(f"Verses: {', '.join(info.verses[:VERSES])}")
    for label, description in job.wikidata:
        parts.append(f"Wikidata: {d.scrub(label)}" + (f" - {d.scrub(description)}" if description else ""))
    parts.append("Candidates:")
    for option in job.options:
        described = " | ".join(d.scrub(text) for text in option.texts if d.scrub(text))
        line = f"{option.key}: {d.scrub(option.name)}, {option.kind}, {option.section}." + (
            f" {described}." if described else ""
        )
        parts.append(f"{line} Verses: {', '.join(option.verses)}")
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": "\n".join(parts)}]


def saved_path(folder: Path, place_id: str) -> Path:
    return d.saved_path(folder, place_id)


def _write(path: Path, data: object) -> None:
    """Write JSON through a temporary file and replace, so a stop never leaves half a file."""
    temporary = path.with_suffix(".tmp")
    try:
        temporary.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(temporary, path)
    except OSError:
        temporary.unlink(missing_ok=True)
        raise


def _is_saved(path: Path) -> bool:
    """A saved answer that is readable; a damaged file counts as not saved, so the place is asked again."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return (
        isinstance(data, dict)
        and isinstance(data.get("place"), str)
        and (isinstance(data.get("picks"), list) or isinstance(data.get("rejected"), str))
    )


def _unsaved(plan: Plan, folder: Path) -> tuple[list[str], int]:
    todo = []
    for place_id in [*sorted(plan.group_a), *sorted(plan.group_b)]:
        if not _is_saved(saved_path(folder, place_id)):
            todo.append(place_id)
    return todo, len(plan.group_a) + len(plan.group_b) - len(todo)


def run(
    plan: Plan,
    transport: d.Transport,
    key: str,
    out: Path,
    model: str = d.MODEL,
    limit: int | None = None,
    sleep: Callable[[float], None] = time.sleep,
    wikidata_folder: Path | None = None,
    wikidata_transport: Callable[[str], str] | None = None,
) -> dict[str, int]:
    """Ask for each place that has no saved answer; one file per place, so a rerun costs nothing."""
    base = out / model
    folder = base / "places"
    folder.mkdir(parents=True, exist_ok=True)
    todo, reused = _unsaved(plan, folder)
    counts = {"asked": 0, "reused": reused, "rejected": 0, "no candidate": 0}
    listed = base / NO_CANDIDATE
    before: list[dict[str, str]] | None = None
    none: dict[str, str] = {}
    try:
        before = json.loads(listed.read_text(encoding="utf-8"))
        none = {e["place"]: e["name"] for e in before}
    except (OSError, ValueError, KeyError, TypeError):
        before = None  # no list yet, or a damaged one: it is built again from the places that still have no candidate
    none = {place: name for place, name in none.items() if not _is_saved(saved_path(folder, place))}
    try:
        for place_id in track(todo, "[1/1] disambiguate places", "place"):
            if limit is not None and counts["asked"] >= limit:
                break
            job = job_for(
                plan, place_id, wikidata_folder or WIKIDATA_FOLDER, wikidata_transport or wikidata.fetch, sleep
            )
            if job is None:
                none[place_id] = plan.infos[place_id].name
                counts["no candidate"] += 1
                continue
            messages = question(job)
            for _ in range(d.REASKS + 1):
                text = d._call(messages, job.info.name, transport, model, key, sleep)
                try:
                    answer, refused = d.parse_answer(text, frozenset(job.tags)), None
                    break
                except d.AnswerError as error:
                    answer, refused = None, str(error)
            saved: dict[str, object] = {
                "heading": job.info.name,
                "place": place_id,
                "model": model,
                "date": _date.today().isoformat(),
                "tags": dict(job.tags),
                "raw": text,
            }
            if answer is None:
                saved["rejected"] = refused
                counts["rejected"] += 1
            else:
                saved.update(picks=list(answer.picks), reason=answer.reason)
            _write(saved_path(folder, place_id), saved)
            counts["asked"] += 1
    finally:  # the list is kept also when the run stops on an error, so that no place is lost from it
        entries = [
            {"place": p, "name": n}
            for p, n in sorted(none.items())
            if p in plan.group_b and not _is_saved(saved_path(folder, p))
        ]
        if entries != before:
            try:
                _write(listed, entries)
            except OSError:
                if sys.exc_info()[0] is None:  # a failed write must not hide the error that stopped the run
                    raise
    return counts


def main_places(
    args: argparse.Namespace,
    transport: d.Transport,
    env: Mapping[str, str] | None,
    wikidata_transport: Callable[[str], str] | None,
) -> int:
    plan = collect(args.sources)
    folder = args.out / args.model / "places"
    if args.dry_run:
        todo, reused = _unsaved(plan, folder)
        a = sum(place_id in plan.group_a for place_id in todo)
        print(
            f"{a} group A job(s), {len(todo) - a} place(s) need a Wikidata lookup, {reused} already answered; "
            "nothing sent"
        )
        return 0
    progress.enable(sys.stderr.isatty())
    try:
        counts = run(
            plan,
            transport,
            d.load_key(env, args.env_file),
            args.out,
            args.model,
            args.limit,
            wikidata_folder=WIKIDATA_FOLDER,
            wikidata_transport=wikidata_transport,
        )
    except (d.RunError, wikidata.WikidataError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    print(
        f"asked {counts['asked']}, reused {counts['reused']}, rejected answers {counts['rejected']}, "
        f"no candidate {counts['no candidate']} ({len(plan.group_a) + len(plan.group_b)} places)"
    )
    return 0
