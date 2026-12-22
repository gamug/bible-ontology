"""Write graph content as `<source>/<kind>-<NNNN>.ttl` shards (adr-009, adr-015).

The writer is our own so that the bytes depend only on the triples and a shard can be cut at an exact
size: one fixed prefix block, then one block per subject, in sorted order.
"""

import re
import shutil
from collections.abc import Mapping
from pathlib import Path

from rdflib import RDF, XSD, Graph, Literal, URIRef

from bible_ontology import progress
from bible_ontology.passage import BO
from bible_ontology.textguard import unapproved_text

LIMIT = 50 * 1024 * 1024
HEADER = f"@prefix bo: <{BO}> .\n@prefix xsd: <{XSD}> .\n\n"
_PLAIN_NAME = re.compile(r"[a-z0-9][a-z0-9-]*")
_LOCAL = re.compile(r"[A-Za-z]+")
_SHARD = re.compile(r"[a-z0-9][a-z0-9-]*-\d{4}\.ttl")


class ShardError(ValueError):
    """The content cannot be written; no output is changed."""


def _term(term) -> str:
    if isinstance(term, URIRef):
        for prefix, namespace in (("bo", str(BO)), ("xsd", str(XSD))):
            local = term.removeprefix(namespace)
            if local != str(term) and _LOCAL.fullmatch(local):
                return f"{prefix}:{local}"
        try:
            return term.n3()
        except Exception as error:  # rdflib raises a bare Exception for an unwritable IRI
            raise ShardError(f"not a writable IRI: {str(term)!r}") from error
    if isinstance(term, Literal):
        return term.n3()
    raise ShardError("blank nodes have no stable name, so graph content may not use them")


def _blocks(graph: Graph) -> list[str]:
    subjects: dict = {}
    for subject, predicate, value in graph:
        arc = (predicate != RDF.type, "a" if predicate == RDF.type else _term(predicate), _term(value))
        subjects.setdefault(_term(subject), []).append(arc)
    return [
        f"{subject} " + " ;\n    ".join(f"{predicate} {value}" for _, predicate, value in sorted(arcs)) + " .\n\n"
        for subject, arcs in sorted(subjects.items())
    ]


def _shards(kind: str, graph: Graph, limit: int) -> list[bytes]:
    header = HEADER.encode()
    shards, parts, size = [], [header], len(header)
    for block in (b.encode() for b in _blocks(graph)):
        if len(header) + len(block) > limit:
            raise ShardError(f"{kind}: one subject is larger than the {limit}-byte shard limit")
        if size + len(block) > limit:
            shards.append(b"".join(parts))
            parts, size = [header], len(header)
        parts.append(block)
        size += len(block)
    if len(parts) > 1:
        shards.append(b"".join(parts))
    return shards


def write_shards(out: Path, source: str, kinds: Mapping[str, Graph], limit: int = LIMIT) -> list[Path]:
    """Write every kind of one source, replacing its folder under `out` only when all of it succeeds."""
    if not all(_PLAIN_NAME.fullmatch(name) for name in (source, *kinds)):
        raise ShardError(f"source and kind names are plain lower-case words, got {source!r}, {sorted(kinds)}")
    files = {}
    for kind, graph in progress.track(sorted(kinds.items()), "[4/4] build shards", "kind"):
        found = unapproved_text(graph)
        if found:
            raise ShardError(f"{kind}: unapproved text at {found[:5]} ({len(found)} in all)")
        for number, content in enumerate(_shards(kind, graph, limit), start=1):
            files[f"{kind}-{number:04}.ttl"] = content

    target = out / source
    if target.exists() and not all(p.is_file() and _SHARD.fullmatch(p.name) for p in target.iterdir()):
        raise ShardError(f"{target} holds something other than shards, so it is not replaced")
    partial = out / f"{source}.partial"
    shutil.rmtree(partial, ignore_errors=True)
    partial.mkdir(parents=True)
    for name, content in progress.track(list(files.items()), "[4/4] write shards", "file"):
        (partial / name).write_bytes(content)
    previous = out / f"{source}.previous"
    shutil.rmtree(previous, ignore_errors=True)
    if target.exists():
        target.rename(previous)
    try:
        partial.rename(target)
    except OSError:
        if previous.exists():
            previous.rename(target)
        raise
    shutil.rmtree(previous, ignore_errors=True)
    return [target / name for name in files]
