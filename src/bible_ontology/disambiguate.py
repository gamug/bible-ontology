"""Ask a model which TIPNR names a Nave's heading means, and read its answer (FR-022, adr-028).

The question holds the heading, the first lines of its Nave's entry and, for each candidate, TIPNR's kind,
section and short descriptions. Candidates are named c1, c2, ... so that no tag, and so no verse reference,
is sent. A pick is never identity: it is a labelled suggestion that the graph keeps apart (adr-012, adr-013).
"""

import argparse
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date as _date
from pathlib import Path

from bible_ontology import progress
from bible_ontology.name_match import Match, find_matches
from bible_ontology.nave import Parsed as NaveParsed
from bible_ontology.nave import parse as parse_nave
from bible_ontology.nave import read_patch
from bible_ontology.progress import track
from bible_ontology.tipnr import Record
from bible_ontology.tipnr import parse as parse_tipnr

NAVE_LINES = 12  # how many lines of a Nave's entry are sent
LINE_LIMIT = 200  # characters kept of one line or one description
REASON_LIMIT = 300  # longest reason kept; a longer one is more likely to quote the entry than to explain
_VERSE = re.compile(r"\(?\b[1-3]?[A-Za-z]{2,5}\.\d{1,3}(?:\.\d{1,3})?(?:-[A-Za-z0-9.]+)?\)?")
_SPACES = re.compile(r"\s+")

URL = "https://api.deepseek.com/chat/completions"
MODEL = "deepseek-flash"
KEY_NAME = "LLM_API_KEY"
CACHE = Path("build/disambiguate")
SOURCES = Path(".cache/sources")
RETRIES = 3
REASKS = 2  # extra questions when an answer cannot be read
Transport = Callable[[list[dict[str, str]], str, str], str]  # messages, model, key -> the model's text

SYSTEM = (
    "You decide which Bible name a topical heading means. Reply with JSON only: "
    '{"picks": [candidate ids], "reason": "one short sentence"}. '
    "Pick every candidate the heading's entry plausibly describes; the entry often has several numbered senses, "
    "so more than one pick is normal. Pick none and give a reason if no candidate fits. Use only the given ids."
)


class AnswerError(ValueError):
    """The model's answer cannot be used; the reason says why and the heading is reported, never guessed."""


@dataclass(frozen=True)
class Option:
    """One candidate as the model sees it."""

    key: str  # c1, c2, ...
    kind: str
    section: str
    texts: tuple[str, ...]  # TIPNR's own short descriptions, in order


@dataclass(frozen=True)
class Answer:
    picks: tuple[str, ...]
    reason: str


def scrub(text: str) -> str:
    """Whitespace folded, verse references removed and the length capped."""
    plain = _SPACES.sub(" ", _VERSE.sub("", text)).strip()
    return plain if len(plain) <= LINE_LIMIT else plain[: LINE_LIMIT - 1].rstrip() + "…"


def question(heading: str, entry: list[str], options: list[Option]) -> list[dict[str, str]]:
    """The chat messages for one heading: its first entry lines (no verse reference) and the candidates."""
    lines = [scrub(line) for line in entry[:NAVE_LINES] if scrub(line)]
    parts = [f"Heading: {heading}", "Entry:", *(f"- {line}" for line in lines), "Candidates:"]
    for option in options:
        described = " | ".join(scrub(text) for text in option.texts if scrub(text))
        parts.append(f"{option.key}: {option.kind}, {option.section}. {described}".rstrip())
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": "\n".join(parts)}]


def parse_answer(text: str, keys: set[str] | frozenset[str]) -> Answer:
    """Read `{"picks": [...], "reason": ...}`; every pick is one of `keys`, and none at all is allowed."""
    body = text.strip()
    if body.startswith("```"):
        body = re.sub(r"^```\w*\s*|\s*```$", "", body)
    try:
        data = json.loads(body)
    except json.JSONDecodeError as error:
        raise AnswerError(f"the answer is not JSON: {error.msg}") from error
    if not isinstance(data, dict) or set(data) != {"picks", "reason"}:
        raise AnswerError('the answer must be an object with exactly "picks" and "reason"')
    picks, reason = data["picks"], data["reason"]
    if not isinstance(picks, list) or not all(isinstance(pick, str) for pick in picks):
        raise AnswerError('"picks" must be a list of candidate ids')
    if not isinstance(reason, str) or not reason.strip():
        raise AnswerError('"reason" must be a non-blank sentence')
    if len(reason.strip()) > REASON_LIMIT:
        raise AnswerError(f'"reason" is longer than {REASON_LIMIT} characters')
    unknown = [pick for pick in picks if pick not in keys]
    if unknown:
        raise AnswerError(f"a pick is not one of the candidates: {unknown[0]!r}")
    if len(set(picks)) != len(picks):
        raise AnswerError("a candidate is picked twice")
    return Answer(tuple(picks), _SPACES.sub(" ", reason).strip())


class RunError(RuntimeError):
    """The run cannot go on; the message names the heading or the setting and never holds the key."""


@dataclass(frozen=True)
class Job:
    """One ambiguous heading: what is asked, and which TIPNR tag each candidate id stands for."""

    heading: str
    entry: tuple[str, ...]
    options: tuple[Option, ...]
    tags: Mapping[str, str]


def load_key(env: Mapping[str, str] | None = None, path: Path = Path(".env")) -> str:
    """The key from the environment, else from the `LLM_API_KEY=` line of `.env`; it is never shown."""
    env = os.environ if env is None else env
    if env.get(KEY_NAME, "").strip():
        return env[KEY_NAME].strip()
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            name, _, value = line.partition("=")
            if name.strip() == KEY_NAME and value.strip().strip("\"'"):
                return value.strip().strip("\"'")
    raise RunError(f"{KEY_NAME} is not set in the environment or in {path}")


def option_texts(record: Record) -> tuple[str, ...]:
    """TIPNR's own short descriptions of a record, in order, none of them blank."""
    texts = [record.description or "", *(record.fields.get(f, "") for f in ("@Briefest", "@Brief", "@Short"))]
    return tuple(t for t in texts if t)


def jobs_from(matches: list[Match], nave: NaveParsed) -> list[Job]:
    """The headings with several TIPNR candidates, in file order."""
    entries: dict[str, list[str]] = {}
    for line in nave.lines:
        entries.setdefault(line.heading, []).append(line.text)
    jobs = []
    for match in matches:
        if len(match.candidates) < 2:
            continue
        options, tags = [], {}
        for number, candidate in enumerate(match.candidates, 1):
            record = candidate.record
            key = f"c{number}"
            options.append(Option(key, record.kind, record.section, option_texts(record)))
            tags[key] = record.tag
        jobs.append(Job(match.heading, tuple(entries[match.heading][1:]), tuple(options), tags))
    return jobs


def collect(sources: Path = SOURCES) -> list[Job]:
    """The ambiguous headings from the pinned inputs."""
    nave = parse_nave((sources / "nave/NavesTopicalDictionary.csv").read_text(encoding="utf-8"), patches=[read_patch()])
    tipnr = parse_tipnr((sources / "tipnr/tipnr.txt").read_text(encoding="utf-8"))
    matches, _ = find_matches(nave, tipnr)
    return jobs_from(matches, nave)


def deepseek(
    messages: list[dict[str, str]], model: str, key: str, *, json_mode: bool = True, temperature: float = 0.0
) -> str:
    """One call to the chat endpoint; by default a JSON answer at temperature 0 (the disambiguation calls)."""
    request_body: dict = {"model": model, "messages": messages, "temperature": temperature}
    if json_mode:
        request_body["response_format"] = {"type": "json_object"}
    body = json.dumps(request_body).encode()
    request = urllib.request.Request(
        URL, data=body, headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"}
    )
    with urllib.request.urlopen(request, timeout=120) as reply:
        return json.load(reply)["choices"][0]["message"]["content"]


def saved_path(folder: Path, heading: str) -> Path:
    return folder / (hashlib.sha1(heading.encode("utf-8")).hexdigest()[:16] + ".json")


def _call(
    messages: list[dict[str, str]],
    label: str,
    transport: Transport,
    model: str,
    key: str,
    sleep: Callable[[float], None],
) -> str:
    last = ""
    for attempt in range(RETRIES):
        try:
            return transport(messages, model, key)
        except (urllib.error.URLError, TimeoutError, KeyError, ValueError, OSError) as error:
            last = str(error).replace(key, "***")
            if attempt + 1 < RETRIES:
                sleep(2.0**attempt)
    raise RunError(f"{label}: the call failed {RETRIES} times ({last}); run it again to resume")


def _ask(job: Job, transport: Transport, model: str, key: str, sleep: Callable[[float], None]) -> str:
    return _call(question(job.heading, list(job.entry), list(job.options)), job.heading, transport, model, key, sleep)


def run(
    jobs: list[Job],
    transport: Transport,
    key: str,
    folder: Path,
    model: str = MODEL,
    limit: int | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> dict[str, int]:
    """Ask for each heading that has no saved answer; one file per heading, so a rerun costs nothing."""
    folder = folder / model
    folder.mkdir(parents=True, exist_ok=True)
    counts = {"asked": 0, "reused": 0, "rejected": 0}
    todo = []
    for job in jobs:
        if saved_path(folder, job.heading).is_file():
            counts["reused"] += 1
        else:
            todo.append(job)
    for job in track(todo[:limit] if limit is not None else todo, "[1/1] disambiguate", "heading"):
        for _ in range(REASKS + 1):  # a model that breaks the format once often does not twice
            text = _ask(job, transport, model, key, sleep)
            try:
                answer, refused = parse_answer(text, frozenset(job.tags)), None
                break
            except AnswerError as error:
                answer, refused = None, str(error)
        saved: dict[str, object] = {
            "heading": job.heading,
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
        saved_path(folder, job.heading).write_text(json.dumps(saved, ensure_ascii=False, indent=1), encoding="utf-8")
        counts["asked"] += 1
    return counts


def main(
    argv: list[str] | None = None,
    transport: Transport = deepseek,
    env: Mapping[str, str] | None = None,
    wikidata_transport: Callable[[str], str] | None = None,
) -> int:
    parser = argparse.ArgumentParser(prog="python -m bible_ontology.disambiguate", description=__doc__.splitlines()[0])
    parser.add_argument("--limit", type=int, help="ask at most this many headings, then stop")
    parser.add_argument("--dry-run", action="store_true", help="send nothing; say how many headings would be asked")
    parser.add_argument("--model", default=MODEL)
    parser.add_argument("--env-file", type=Path, default=Path(".env"), help="where LLM_API_KEY is read if not set")
    parser.add_argument("--sources", type=Path, default=SOURCES)
    parser.add_argument("--out", type=Path, default=CACHE, help="where the answers are saved, one file per heading")
    parser.add_argument("--places", action="store_true", help="match geocoded places to TIPNR places (adr-030)")
    args = parser.parse_args(argv)
    if args.places:
        from bible_ontology import place_jobs  # imported here: place_jobs needs this module

        return place_jobs.main_places(args, transport, env, wikidata_transport)
    jobs = collect(args.sources)
    if args.dry_run:
        saved = sum(saved_path(args.out / args.model, job.heading).is_file() for job in jobs)
        print(
            f"{len(jobs)} ambiguous heading(s), {saved} already answered, {len(jobs) - saved} would be asked; nothing sent"
        )
        return 0
    progress.enable(sys.stderr.isatty())
    try:
        counts = run(jobs, transport, load_key(env, args.env_file), args.out, args.model, args.limit)
    except RunError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    print(
        f"asked {counts['asked']}, reused {counts['reused']}, rejected answers {counts['rejected']} ({len(jobs)} headings)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
