"""Read-only graph loader over the built shards: a SQLite index of edges, claims and passages (WI-034, adr-037).

The index is built from `build/<source>/<kind>-NNNN.ttl`, one shard at a time, and it is rebuilt only for the shards
whose SHA-256 or `rdflib` version changed. A shard is parsed whole, so RAM grows with the size of the largest shard.
A claim without `bo:claimSubject` is skipped, and where a property has several values the smallest (as text) is kept.
`GraphStore` opens the index read-only; nothing under `build/` is written and nothing is uploaded.
"""

import argparse
import hashlib
import json
import sqlite3
import sys
import unicodedata
from collections.abc import Iterable
from contextlib import closing
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote, unquote

import rdflib
from rdflib import RDF, RDFS, URIRef

from bible_ontology import progress as bars
from bible_ontology.passage import BO

DEFAULT_DB = Path(".cache") / "graph" / "index.sqlite"
DEFAULT_ONTOLOGY = Path("ontology")
VERSION = 3  # bump when the layout or the extraction changes, so an old index is rebuilt
KINDS = ("NameMatch", "PlaceMatch", "AlignmentClaim", "Claim")  # the most specific type wins
CLAIM_TYPES = {BO[kind]: kind for kind in KINDS}
SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS shard (path TEXT PRIMARY KEY, sha256 TEXT NOT NULL, rdflib TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS edge (
    subject TEXT NOT NULL, predicate TEXT NOT NULL, object TEXT NOT NULL, shard TEXT NOT NULL,
    PRIMARY KEY (subject, predicate, object, shard)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS edge_shard ON edge (shard);
CREATE TABLE IF NOT EXISTS claim (
    iri TEXT NOT NULL, predicate TEXT, subject TEXT NOT NULL, object TEXT, kind TEXT NOT NULL, ambiguous INTEGER,
    method TEXT, marker TEXT, descent_kind TEXT, votes INTEGER, score REAL, source TEXT, candidate_count INTEGER,
    shard TEXT NOT NULL, PRIMARY KEY (iri, shard)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS claim_subject ON claim (subject, predicate, object);
CREATE INDEX IF NOT EXISTS claim_object ON claim (object);
CREATE INDEX IF NOT EXISTS claim_shard ON claim (shard);
CREATE TABLE IF NOT EXISTS backed (
    claim TEXT NOT NULL, passage TEXT NOT NULL, shard TEXT NOT NULL, PRIMARY KEY (claim, passage, shard)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS backed_shard ON backed (shard);
CREATE TABLE IF NOT EXISTS passage (
    iri TEXT NOT NULL, book_order INTEGER NOT NULL, from_ordinal INTEGER NOT NULL, to_ordinal INTEGER NOT NULL,
    shard TEXT NOT NULL, PRIMARY KEY (iri, shard)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS passage_ordinals ON passage (from_ordinal, to_ordinal);
CREATE INDEX IF NOT EXISTS passage_shard ON passage (shard);
CREATE TABLE IF NOT EXISTS label (
    iri TEXT NOT NULL, text TEXT NOT NULL, shard TEXT NOT NULL, PRIMARY KEY (iri, shard)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS label_shard ON label (shard);
CREATE TABLE IF NOT EXISTS source (
    iri TEXT NOT NULL, label TEXT NOT NULL, licence TEXT NOT NULL, attribution TEXT NOT NULL, url TEXT,
    shard TEXT NOT NULL, PRIMARY KEY (iri, shard)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS source_shard ON source (shard);
CREATE TABLE IF NOT EXISTS location (
    iri TEXT NOT NULL, latitude REAL NOT NULL, longitude REAL NOT NULL, confidence REAL, tipnr_tag TEXT,
    shard TEXT NOT NULL, PRIMARY KEY (iri, shard)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS location_tag ON location (tipnr_tag);
CREATE INDEX IF NOT EXISTS location_shard ON location (shard);
CREATE TABLE IF NOT EXISTS describes (
    description TEXT NOT NULL, target TEXT NOT NULL, shard TEXT NOT NULL, PRIMARY KEY (description, target, shard)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS describes_shard ON describes (shard);
"""


class GraphStoreError(Exception):
    """The index or a shard cannot be used; the message names what to run."""


@dataclass(frozen=True)
class Edge:
    subject: str
    predicate: str
    object: str


@dataclass(frozen=True)
class Claim:
    iri: str
    kind: str
    predicate: str | None
    subject: str
    object: str | None
    passages: tuple[str, ...]
    marker: str | None
    descent_kind: str | None
    votes: int | None
    score: float | None
    source: str | None
    ambiguous: bool | None
    method: str | None
    candidate_count: int | None


@dataclass(frozen=True)
class NameMatch:
    subject: str
    target: str
    ambiguous: bool
    method: str
    candidate_count: int
    source: str | None


@dataclass(frozen=True)
class LabelMatch:
    iri: str
    label: str
    kind: str  # the segment after /id/ in the IRI (person, place, group, topic, searchtopic, other), else "other"


@dataclass(frozen=True)
class Source:
    iri: str
    name: str
    licence: str
    attribution: str
    url: str | None


@dataclass(frozen=True)
class Location:
    iri: str
    latitude: float
    longitude: float
    confidence: float | None
    tipnr_tag: str | None


def _placeholders(count: int) -> str:
    """The SQL placeholders for `count` bound values: "?,?,?"."""
    return ",".join(["?"] * count)


def _whole(value, default: int | None = None) -> int | None:
    """The value as an int, or the default when it is not a finite number or a numeric text."""
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        return default


@lru_cache(maxsize=65536)
def fold(text: str) -> str:
    """The text in lower case without accents, so "Moisés" and "moises" compare equal."""
    plain = unicodedata.normalize("NFKD", text.casefold())
    return unicodedata.normalize("NFC", "".join(c for c in plain if not unicodedata.combining(c)))


def _like(text: str) -> str:
    """The text with the LIKE wildcards and the escape character made literal (ESCAPE '\\')."""
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _kind_of(iri: str) -> str:
    _, found, rest = iri.partition("/id/")
    kind = rest.partition("/")[0] if found and "/" in rest else ""
    return kind or "other"


def read_chainable(ontology: Path) -> frozenset[str]:
    """The IRIs of the properties annotated `bo:chainable true` in ontology/*.ttl."""
    files = sorted(Path(ontology).glob("*.ttl"))
    if not files:
        raise GraphStoreError(f"{ontology}: no Turtle file of the ontology is there")
    graph = rdflib.Graph()
    for path in files:
        try:
            graph.parse(path, format="turtle")
        except (SyntaxError, ValueError, OSError) as error:
            raise GraphStoreError(f"{path}: cannot be read as Turtle ({error})") from None
    return frozenset(
        str(subject) for subject, value in graph.subject_objects(BO.chainable) if str(value).lower() == "true"
    )


def _first(values: list) -> str | None:
    texts = sorted(str(v) for v in values)
    return texts[0] if texts else None


def _int(values: list) -> int | None:
    try:
        return int(_first(values))  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


def _float(values: list) -> float | None:
    try:
        return float(_first(values))  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


def _bool(values: list) -> bool | None:
    text = _first(values)
    return None if text is None else text.lower() == "true"


_CLAIM_PREDICATES = {
    BO[name]
    for name in [
        "claimSubject",
        "claimPredicate",
        "claimObject",
        "nameMatchTarget",
        "placeMatchTarget",
        "backedBy",
        "marker",
        "descentKind",
        "votes",
        "score",
        "source",
        "ambiguous",
        "candidateCount",
        "method",
        "fromOrdinal",
        "toOrdinal",
        "sourceName",
        "licence",
        "attribution",
        "sourceUrl",
        "latitude",
        "longitude",
        "confidence",
        "tipnrTag",
        "describes",  # the link of a description to its node; bo:descriptionText is never read (adr-037 amendment)
    ]
}
_LABELS = {BO.labelEn, RDFS.label}


def parse_shard(path: Path, chainable: Iterable[str]) -> dict[str, list]:
    """The rows of one shard: shortcut edges, claims with their backing, passages, labels and sources."""
    graph = rdflib.Graph()
    try:
        graph.parse(path, format="turtle")
    except (SyntaxError, ValueError, OSError) as error:
        raise GraphStoreError(
            f"{path}: cannot be read as Turtle ({error}); rebuild it with `uv run python -m bible_ontology.convert`"
        ) from None
    wanted = {URIRef(p) for p in chainable}
    types: dict = {}
    props: dict = {}
    labels: dict = {}
    edges = set()
    for s, p, o in graph:
        if p == RDF.type:
            types.setdefault(s, []).append(o)
        elif p in _CLAIM_PREDICATES:
            props.setdefault(s, {}).setdefault(p, []).append(o)
        elif p in _LABELS:
            labels.setdefault(s, []).append(o)
        if p in wanted and isinstance(o, URIRef):
            edges.add((str(s), str(p), str(o)))
    rows: dict[str, list] = {
        "edge": sorted(edges),
        "claim": [],
        "backed": [],
        "passage": [],
        "label": [],
        "source": [],
        "location": [],
        "describes": [],
    }
    for subject in sorted(types, key=str):
        values = props.get(subject, {})
        kinds = {CLAIM_TYPES[t] for t in types[subject] if t in CLAIM_TYPES}
        if kinds:
            kind = next(k for k in KINDS if k in kinds)
            owner = _first(values.get(BO.claimSubject, []))
            if owner is None:
                continue
            target = (
                BO.nameMatchTarget
                if kind == "NameMatch"
                else BO.placeMatchTarget
                if kind == "PlaceMatch"
                else BO.claimObject
            )
            ambiguous = _bool(values.get(BO.ambiguous, []))
            rows["claim"].append(
                (
                    str(subject),
                    _first(values.get(BO.claimPredicate, [])),
                    owner,
                    _first(values.get(target, [])),
                    kind,
                    None if ambiguous is None else int(ambiguous),
                    _first(values.get(BO.method, [])),
                    ",".join(sorted(str(v) for v in values.get(BO.marker, []))) or None,
                    _first(values.get(BO.descentKind, [])),
                    _int(values.get(BO.votes, [])),
                    _float(values.get(BO.score, [])),
                    _first(values.get(BO.source, [])),
                    _int(values.get(BO.candidateCount, [])),
                )
            )
            rows["backed"] += [(str(subject), str(p)) for p in sorted({str(v) for v in values.get(BO.backedBy, [])})]
        if BO.Passage in types[subject]:
            start, end = _int(values.get(BO.fromOrdinal, [])), _int(values.get(BO.toOrdinal, []))
            if start is not None and end is not None:
                rows["passage"].append((str(subject), start // 1_000_000, start, end))
        if BO.Location in types[subject]:
            lat, lon = _float(values.get(BO.latitude, [])), _float(values.get(BO.longitude, []))
            if lat is not None and lon is not None:
                rows["location"].append(
                    (
                        str(subject),
                        lat,
                        lon,
                        _float(values.get(BO.confidence, [])),
                        _first(values.get(BO.tipnrTag, [])),
                    )
                )
        if BO.AiDescription in types[subject]:
            rows["describes"] += [(str(subject), t) for t in sorted({str(v) for v in values.get(BO.describes, [])})]
        if BO.Source in types[subject]:
            name = _first(values.get(BO.sourceName, []))
            if name is not None:
                rows["source"].append(
                    (
                        str(subject),
                        name,
                        _first(values.get(BO.licence, [])) or "",
                        _first(values.get(BO.attribution, [])) or "",
                        _first(values.get(BO.sourceUrl, [])),
                    )
                )
    for subject, values in sorted(labels.items(), key=lambda item: str(item[0])):
        text = _first(values)
        if text:
            rows["label"].append((str(subject), text))
    return rows


def _sidecar(build: Path, source: str) -> dict:
    try:
        data = json.loads((build / f"{source}.triples.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _finished_shards(build: Path) -> list[tuple[str, Path]]:
    folders = sorted(p for p in build.iterdir() if p.is_dir() and (build / f"{p.name}.done").is_file())
    return [(f"{folder.name}/{shard.name}", shard) for folder in folders for shard in sorted(folder.glob("*.ttl"))]


def _insert(db: sqlite3.Connection, path: str, rows: dict[str, list]) -> None:
    for table, marks in (
        ("edge", 4),
        ("claim", 14),
        ("backed", 3),
        ("passage", 5),
        ("label", 3),
        ("source", 6),
        ("location", 6),
        ("describes", 3),
    ):
        db.executemany(
            f"INSERT OR REPLACE INTO {table} VALUES ({_placeholders(marks)})", [(*row, path) for row in rows[table]]
        )


def _forget(db: sqlite3.Connection, path: str) -> None:
    for table in ("edge", "claim", "backed", "passage", "label", "source", "location", "describes"):
        db.execute(f"DELETE FROM {table} WHERE shard = ?", (path,))
    db.execute("DELETE FROM shard WHERE path = ?", (path,))


def build_index(build: Path, db: Path, ontology: Path = DEFAULT_ONTOLOGY, *, progress: bool = True) -> int:
    """Index the shards of every finished source into `db`; return the number of shards parsed.

    A shard whose SHA-256 and `rdflib` version match the recorded ones is skipped, so a rerun, or a run that follows a
    stopped one, parses only the missing or changed shards; each shard is one transaction.
    """
    build, db = Path(build), Path(db)
    if not build.is_dir():
        raise GraphStoreError(
            f"{build}: is not a folder; build the graph first with `uv run python -m bible_ontology.convert <source>`"
        )
    chainable = read_chainable(ontology)
    shards = _finished_shards(build)
    digests = {}
    for path, shard in shards:
        source, name = path.split("/")
        digest = hashlib.sha256(shard.read_bytes()).hexdigest()
        recorded = _sidecar(build, source).get(name)
        if not isinstance(recorded, dict) or recorded.get("sha256") != digest:
            raise GraphStoreError(
                f"{path}: the shard does not match {source}.triples.json; "
                f"rebuild it with `uv run python -m bible_ontology.convert {source}`"
            )
        digests[path] = digest
    db.parent.mkdir(parents=True, exist_ok=True)
    stamp = json.dumps({"version": VERSION, "chainable": sorted(chainable)})
    try:
        with closing(sqlite3.connect(db)) as conn:
            return _sync(conn, shards, digests, chainable, stamp, progress)
    except sqlite3.Error as error:
        raise GraphStoreError(f"{db}: cannot be used as the graph index ({error}); delete it and rebuild") from None


def _reset(conn: sqlite3.Connection) -> None:
    """Drop every table and index, so an index of another layout or ontology is rebuilt from scratch."""
    for kind, name in conn.execute("SELECT type, name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'").fetchall():
        if kind == "table":
            conn.execute(f'DROP TABLE IF EXISTS "{name}"')
    conn.commit()


def _sync(conn, shards, digests, chainable, stamp, progress) -> int:
    version = rdflib.__version__
    try:
        row = conn.execute("SELECT value FROM meta WHERE key = 'stamp'").fetchone()
    except sqlite3.OperationalError:  # no meta table: a new file, or one of another layout
        row = None
    if row is None or row[0] != stamp:
        _reset(conn)
    conn.executescript(SCHEMA)
    if row is None or row[0] != stamp:
        conn.execute("INSERT OR REPLACE INTO meta VALUES ('stamp', ?)", (stamp,))
        conn.execute("INSERT OR REPLACE INTO meta VALUES ('complete', '0')")
        conn.commit()
    recorded = dict(conn.execute("SELECT path, sha256 || ' ' || rdflib FROM shard"))
    gone = sorted(set(recorded) - set(digests))
    todo = [(p, s) for p, s in shards if recorded.get(p) != f"{digests[p]} {version}"]
    if gone or todo:
        conn.execute("INSERT OR REPLACE INTO meta VALUES ('complete', '0')")
        conn.commit()
    for path in gone:
        _forget(conn, path)
        conn.commit()
    parsed = 0
    for path, shard in bars.track(todo, "[graph] shards", "shard") if progress else todo:
        rows = parse_shard(shard, chainable)
        try:
            _forget(conn, path)
            _insert(conn, path, rows)
            conn.execute("INSERT INTO shard VALUES (?,?,?)", (path, digests[path], version))
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        parsed += 1
    conn.execute("INSERT OR REPLACE INTO meta VALUES ('complete', '1')")
    conn.commit()
    return parsed


class GraphStore:
    """Read-only queries over the index; opening it writes nothing."""

    def __init__(self, db: Path) -> None:
        db = Path(db)
        if not db.is_file():
            raise GraphStoreError(
                f"{db}: no graph index there; build it with `uv run python -m bible_ontology.graph_store`"
            )
        self._db = sqlite3.connect(f"{db.resolve().as_uri()}?mode=ro", uri=True, check_same_thread=False)
        try:
            complete = self._db.execute("SELECT value FROM meta WHERE key = 'complete'").fetchone()
            stamp = self._db.execute("SELECT value FROM meta WHERE key = 'stamp'").fetchone()
            if not complete or complete[0] != "1" or not stamp:
                raise GraphStoreError(
                    f"{db}: the graph index is not finished; run `uv run python -m bible_ontology.graph_store`"
                )
            self._db.create_function("fold", 1, fold, deterministic=True)
            self._chainable = frozenset(json.loads(stamp[0])["chainable"])
        except sqlite3.Error as error:
            self._db.close()
            raise GraphStoreError(f"{db}: cannot be read as the graph index ({error}); rebuild it") from None
        except BaseException:
            self._db.close()
            raise

    def close(self) -> None:
        self._db.close()

    def chainable(self) -> frozenset[str]:
        return self._chainable

    def neighbours(self, iri: str, properties: Iterable[str]) -> list[Edge]:
        props = sorted(set(properties))
        if not props:
            return []
        marks = _placeholders(len(props))
        query = (
            f"SELECT DISTINCT subject, predicate, object FROM edge WHERE subject = ? AND predicate IN ({marks}) "
            "ORDER BY predicate, object"
        )
        return [Edge(*row) for row in self._db.execute(query, (iri, *props))]

    _CLAIM_COLUMNS = (
        "iri, kind, predicate, subject, object, marker, descent_kind, votes, score, source, ambiguous, method, "
        "candidate_count"
    )

    def _claims(self, query: str, params: tuple) -> list[Claim]:
        found = {}
        for row in self._db.execute(query, params):
            found.setdefault(row[0], row)
        backing = self._backing(list(found))
        return [
            Claim(
                row[0], row[1], row[2], row[3], row[4], backing.get(iri, ()), row[5], row[6], row[7], row[8], row[9],
                None if row[10] is None else bool(row[10]), row[11], row[12],
            )
            for iri, row in found.items()
        ]  # fmt: skip

    def claims_for(self, subject: str, predicate: str | None, obj: str) -> list[Claim]:
        """The claims of this subject, predicate and object; None matches a claim with no predicate (a name match)."""
        query = (
            f"SELECT DISTINCT {self._CLAIM_COLUMNS} FROM claim WHERE subject = ? AND predicate IS ? AND object = ? "
            "ORDER BY iri"
        )
        return self._claims(query, (subject, predicate, obj))

    def claims_from(self, subject: str, predicates: Iterable[str], limit: int = 500) -> list[Claim]:
        """The claims of this subject with one of the predicates (any object), with their backing, by IRI."""
        props = sorted(set(predicates))
        if not props:
            return []
        marks = _placeholders(len(props))
        query = (
            f"SELECT DISTINCT {self._CLAIM_COLUMNS} FROM claim WHERE subject = ? AND predicate IN ({marks}) "
            "ORDER BY predicate, object, iri LIMIT ?"
        )
        return self._claims(query, (subject, *props, limit))

    def claims_to_node(self, obj: str, predicates: Iterable[str], limit: int = 50) -> list[Claim]:
        """The claims with one of the predicates whose object is this node (the reverse of claims_from, for a node
        that is not a passage, such as a name form), with their backing, by predicate, subject, IRI; `limit` 1..50."""
        props = sorted(set(predicates))
        if not props:
            return []
        limit = max(1, min(50, _whole(limit, 50)))
        query = (
            f"SELECT DISTINCT {self._CLAIM_COLUMNS} FROM claim WHERE object = ? AND predicate IN "
            f"({_placeholders(len(props))}) ORDER BY predicate, subject, iri LIMIT ?"
        )
        return self._claims(query, (obj, *props, limit))

    def _backing(self, claims: list[str]) -> dict[str, tuple[str, ...]]:
        """The backing passages of many claims, in few queries."""
        found: dict[str, list[str]] = {}
        for start in range(0, len(claims), 500):
            chunk = claims[start : start + 500]
            query = (
                f"SELECT DISTINCT claim, passage FROM backed WHERE claim IN ({_placeholders(len(chunk))}) "
                "ORDER BY claim, passage"
            )
            for claim, passage in self._db.execute(query, chunk):
                found.setdefault(claim, []).append(passage)
        return {claim: tuple(passages) for claim, passages in found.items()}

    def claim_backing(self, claim_iri: str) -> list[str]:
        return list(self._backing([claim_iri]).get(claim_iri, ()))

    def name_matches(self, iri: str) -> list[NameMatch]:
        query = (
            "SELECT DISTINCT subject, object, ambiguous, method, candidate_count, source FROM claim "
            "WHERE kind = 'NameMatch' AND (subject = ? OR object = ?) ORDER BY subject, object, method"
        )
        return [
            NameMatch(subject, target, bool(ambiguous), method or "", count or 0, source)
            for subject, target, ambiguous, method, count, source in self._db.execute(query, (iri, iri))
        ]

    def passage_range(self, iri: str) -> tuple[int, int] | None:
        query = "SELECT from_ordinal, to_ordinal FROM passage WHERE iri = ? ORDER BY shard LIMIT 1"
        row = self._db.execute(query, (iri,)).fetchone()
        return (row[0], row[1]) if row else None

    def passages_in(self, from_ordinal: int, to_ordinal: int, limit: int) -> list[str]:
        query = (
            "SELECT iri FROM passage WHERE from_ordinal <= ? AND to_ordinal >= ? "
            "GROUP BY iri ORDER BY min(from_ordinal), min(to_ordinal), iri LIMIT ?"
        )
        return [r[0] for r in self._db.execute(query, (to_ordinal, from_ordinal, limit))]

    # the kind of a label's IRI, as _kind_of reads it: the segment after the first /id/ when a / follows it
    _KIND_SQL = "CASE WHEN instr(rest, '/') > 1 THEN substr(rest, 1, instr(rest, '/') - 1) ELSE 'other' END"

    def find_labels(self, text: str, kinds: Iterable[str] | None = None, limit: int = 10) -> list[LabelMatch]:
        """The nodes whose label holds the text, ignoring case and accents: exact, then prefix, then contains, then
        the shorter label first. `kinds` (when not empty) keeps the nodes of exactly those kinds (case-sensitive);
        `limit` is clamped to 1..50 and a limit that is not a number means 10. The text is untrusted: it is bound as a
        parameter and its LIKE wildcards are made literal. Rank, de-duplication and the limit are done in SQL."""
        needle = fold(str(text)).strip()
        if not needle:
            return []
        limit = max(1, min(50, _whole(limit, 10)))
        kinds = [kinds] if isinstance(kinds, str) else kinds
        wanted = sorted({k for k in (kinds or ()) if isinstance(k, str) and k})
        query = (
            "SELECT iri, text, min(printf('%d %06d %s', rank, length(text), text)) AS key FROM ("
            "SELECT iri, text, CASE WHEN f = ? THEN 0 WHEN f LIKE ? ESCAPE '\\' THEN 1 ELSE 2 END AS rank, "
            "CASE WHEN instr(iri, '/id/') > 0 THEN substr(iri, instr(iri, '/id/') + 4) ELSE '' END AS rest "
            "FROM (SELECT iri, text, trim(fold(text)) AS f FROM label WHERE fold(text) LIKE ? ESCAPE '\\')"
            ")"
        )
        params: list = [needle, f"{_like(needle)}%", f"%{_like(needle)}%"]
        if wanted:
            query += f" WHERE {self._KIND_SQL} IN ({_placeholders(len(wanted))})"
            params += wanted
        query += " GROUP BY iri ORDER BY key, iri LIMIT ?"
        params.append(limit)
        return [LabelMatch(iri, label, _kind_of(iri)) for iri, label, _ in self._db.execute(query, params)]

    def claims_to_range(
        self, from_ordinal: int, to_ordinal: int, predicates: Iterable[str] | None = None, limit: int = 20
    ) -> list[Claim]:
        """The claims backed by a passage that overlaps [from_ordinal, to_ordinal] (the reverse of claims_from): the
        best score, then votes, first and a claim without a score last, then by IRI; `limit` is clamped to 1..50."""
        from_ordinal, to_ordinal = _whole(from_ordinal), _whole(to_ordinal)
        if from_ordinal is None or to_ordinal is None or from_ordinal > to_ordinal:
            return []
        from_ordinal, to_ordinal = (max(-(2**63), min(2**63 - 1, n)) for n in (from_ordinal, to_ordinal))
        limit = max(1, min(50, _whole(limit, 20)))
        props = sorted(set(predicates or ()))
        query = (
            "SELECT c.iri FROM claim c WHERE c.iri IN (SELECT claim FROM backed WHERE passage IN "
            "(SELECT iri FROM passage WHERE from_ordinal <= ? AND to_ordinal >= ?))"
        )
        params: list = [to_ordinal, from_ordinal]
        if props:
            query += f" AND c.predicate IN ({_placeholders(len(props))})"
            params += props
        query += (
            " GROUP BY c.iri ORDER BY max(c.score) IS NULL, max(c.score) DESC, max(c.votes) IS NULL, "
            "max(c.votes) DESC, c.iri LIMIT ?"
        )
        return self._in_order([row[0] for row in self._db.execute(query, (*params, limit))])

    def _in_order(self, order: list[str]) -> list[Claim]:
        """The claims with these IRIs, in this order, with their backing."""
        if not order:
            return []
        found = {
            claim.iri: claim
            for claim in self._claims(
                f"SELECT DISTINCT {self._CLAIM_COLUMNS} FROM claim WHERE iri IN ({_placeholders(len(order))}) "
                "ORDER BY iri",
                tuple(order),
            )
        }
        return [found[iri] for iri in order if iri in found]

    def claims_to_object(
        self,
        from_ordinal: int,
        to_ordinal: int,
        predicates: Iterable[str] | None = None,
        limit: int = 20,
        *,
        inside: bool = False,
    ) -> list[Claim]:
        """The claims whose object is a passage that overlaps [from_ordinal, to_ordinal] (the incoming side of a
        passage, such as a cross-reference): the best score, then votes, first and a claim without a score last, then
        by IRI. `inside` keeps only objects wholly within the range. Same tolerance as claims_to_range: ordinals are
        clamped to 64 bits, `limit` to 1..50 and a limit that is not a number means 20."""
        from_ordinal, to_ordinal = _whole(from_ordinal), _whole(to_ordinal)
        if from_ordinal is None or to_ordinal is None or from_ordinal > to_ordinal:
            return []
        from_ordinal, to_ordinal = (max(-(2**63), min(2**63 - 1, n)) for n in (from_ordinal, to_ordinal))
        limit = max(1, min(50, _whole(limit, 20)))
        props = sorted(set(predicates or ()))
        bounds = "from_ordinal >= ? AND to_ordinal <= ?" if inside else "from_ordinal <= ? AND to_ordinal >= ?"
        query = f"SELECT c.iri FROM claim c WHERE c.object IN (SELECT iri FROM passage WHERE {bounds})"
        params: list = [from_ordinal, to_ordinal] if inside else [to_ordinal, from_ordinal]
        if props:
            query += f" AND c.predicate IN ({_placeholders(len(props))})"
            params += props
        query += (
            " GROUP BY c.iri ORDER BY max(c.score) IS NULL, max(c.score) DESC, max(c.votes) IS NULL, "
            "max(c.votes) DESC, c.iri LIMIT ?"
        )
        return self._in_order([row[0] for row in self._db.execute(query, (*params, limit))])

    def source(self, iri: str) -> Source | None:
        row = self._db.execute(
            "SELECT iri, label, licence, attribution, url FROM source WHERE iri = ? ORDER BY shard LIMIT 1", (iri,)
        ).fetchone()
        return Source(*row) if row else None

    def label(self, iri: str) -> str | None:
        row = self._db.execute("SELECT text FROM label WHERE iri = ? ORDER BY shard LIMIT 1", (iri,)).fetchone()
        return row[0] if row else None

    def location(self, iri: str) -> Location | None:
        """The coordinates of a `bo:Location` node, with the confidence and the TIPNR tag where it has them."""
        row = self._db.execute(
            "SELECT iri, latitude, longitude, confidence, tipnr_tag FROM location WHERE iri = ? ORDER BY shard LIMIT 1",
            (iri,),
        ).fetchone()
        return Location(*row) if row else None

    def locations_by_tag(self, tag: str, limit: int = 3) -> list[Location]:
        """The geocoded locations whose TIPNR tag equals this one (the exact-tag join of adr-022), the most confident
        first, then by IRI; `limit` 1..10. A location with no tag is never returned."""
        if not tag:
            return []
        limit = max(1, min(10, _whole(limit, 3)))
        rows = self._db.execute(
            "SELECT iri, latitude, longitude, confidence, tipnr_tag FROM location WHERE tipnr_tag = ? "
            "GROUP BY iri ORDER BY confidence IS NULL, confidence DESC, iri LIMIT ?",
            (tag, limit),
        ).fetchall()
        return [Location(*row) for row in rows]

    def place_match_count(self) -> int:
        """The number of `PlaceMatch` claims of the local `place-match` source (never `place-match-ai`)."""
        return self._db.execute(
            "SELECT count(DISTINCT iri) FROM claim WHERE kind = 'PlaceMatch' AND method = 'name-match' "
            "AND shard LIKE 'place-match/%'"
        ).fetchone()[0]

    def place_match_locations(self, place: str, limit: int = 3) -> list[Location]:
        """The coordinates of the geocoded places that the `place-match` claims name this TIPNR place for.

        A claim runs from the geocoded place (its id is the end of the subject IRI) to the TIPNR place, which is why it
        is read through the object; the geocoded locations are the `openbible-<id>-...` nodes. Most confident first,
        then by IRI; `limit` 1..10. Only claims of the `place-match` source with method `name-match` count.
        """
        limit = max(1, min(10, _whole(limit, 3)))
        subjects = [
            row[0]
            for row in self._db.execute(
                "SELECT DISTINCT subject FROM claim WHERE kind = 'PlaceMatch' AND method = 'name-match' "
                "AND shard LIKE 'place-match/%' AND object = ? ORDER BY subject LIMIT 5",
                (place,),
            )
        ]
        found: dict[str, Location] = {}
        for subject in subjects:
            ident = unquote(subject.rsplit("/", 1)[-1])
            start = subject.split("/id/", 1)[0] + "/id/location/" + quote(f"openbible-{ident}-", safe="")
            for row in self._db.execute(
                "SELECT iri, latitude, longitude, confidence, tipnr_tag FROM location WHERE iri >= ? AND iri < ? "
                "GROUP BY iri",
                (start, start + "\uffff"),
            ):
                found.setdefault(row[0], Location(*row))
        ranked = sorted(found.values(), key=lambda loc: (loc.confidence is None, -(loc.confidence or 0), loc.iri))
        return ranked[:limit]

    def location_source(self, iri: str) -> Source | None:
        """The `Source` of the folder (`geocoding`, `tipnr`) whose shard holds this location, or None."""
        row = self._db.execute("SELECT shard FROM location WHERE iri = ? ORDER BY shard LIMIT 1", (iri,)).fetchone()
        if not row:
            return None
        found = self._db.execute(
            "SELECT iri, label, licence, attribution, url FROM source WHERE shard LIKE ? ORDER BY iri, shard LIMIT 1",
            (row[0].split("/", 1)[0] + "/%",),
        ).fetchone()
        return Source(*found) if found else None

    def described_node(self, description: str) -> str | None:
        """The node a `bo:AiDescription` describes (its `bo:describes` link); the description text is not indexed."""
        row = self._db.execute(
            "SELECT target FROM describes WHERE description = ? ORDER BY target, shard LIMIT 1", (description,)
        ).fetchone()
        return row[0] if row else None

    def counts(self) -> dict[str, int]:
        """The numbers of indexed locations and description links, counts only."""
        return {
            "locations": self._db.execute("SELECT count(DISTINCT iri) FROM location").fetchone()[0],
            "descriptions": self._db.execute("SELECT count(DISTINCT description) FROM describes").fetchone()[0],
        }


def _counts(db: Path) -> str:
    """The text ", N locations, M description links" for the report of a rebuild; counts only, "" when it cannot be read."""
    try:
        store = GraphStore(db)
    except GraphStoreError:
        return ""
    try:
        found = store.counts()
    finally:
        store.close()
    return f", {found['locations']} locations, {found['descriptions']} description links"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="bible_ontology.graph_store", description="Build the SQLite graph index over the shards (WI-034)."
    )
    parser.add_argument("--build", default="build", help="the build folder of finished shards")
    parser.add_argument("--ontology", default=str(DEFAULT_ONTOLOGY), help="the folder of the ontology Turtle files")
    parser.add_argument("--out", default=str(DEFAULT_DB), help="the SQLite file to write")
    args = parser.parse_args(argv)
    bars.enable(sys.stderr.isatty())
    try:
        parsed = build_index(Path(args.build), Path(args.out), Path(args.ontology))
    except GraphStoreError as error:
        print(f"graph_store: {error}", file=sys.stderr)
        return 1
    counts = _counts(Path(args.out))
    print(f"graph_store: {args.out}: {parsed} shards parsed{counts}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
