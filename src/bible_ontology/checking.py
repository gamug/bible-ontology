"""Check a graph against the shapes in chunks, in parallel and resumably (adr-019, RSK-001).

One whole-graph pySHACL call on the TIPNR graph ran for more than 48 minutes with no sign of life.
Here the focus nodes of all shapes are sorted and cut into chunks of a fixed size. A chunk is checked
against the whole graph, so a shape reads exactly what it reads in a whole check; only its focus
nodes are limited. The verdict is therefore the union of the chunk verdicts, whatever the chunk size
or the worker count.

Each finished chunk is kept as `chunk-NNNNN.json` in the work folder, next to a manifest holding a
key made from the data, the shapes, the chunk size and the pySHACL version. A run with the same key
skips the chunks it already has; a different key discards them.

pySHACL has no public way to check some focus nodes while still checking nested shapes on their value
nodes (its `focus_nodes` option drops those too), so this module drives the validator's shapes itself;
the tests compare it with a whole `validate` call on every fixture, and pySHACL is pinned in `uv.lock`.
"""

import hashlib
import json
import os
import tempfile
import time
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor, as_completed
from concurrent.futures.process import BrokenProcessPool
from dataclasses import astuple, dataclass
from pathlib import Path

import pyshacl
from pyshacl.entrypoints import DataGraph
from pyshacl.rdfutil import load_from_source
from pyshacl.validator import Validator
from rdflib import RDF, BNode, Graph, Literal, Namespace
from rdflib.compare import to_isomorphic

SH = Namespace("http://www.w3.org/ns/shacl#")
SHAPES_NS = "https://gamug.github.io/bible-ontology/shapes#"
CHUNK = 500


class WorkerError(RuntimeError):
    """A worker process died, usually for want of memory; the finished chunks are kept."""


@dataclass(frozen=True, order=True)
class Finding:
    """One validation result; `severity` is Violation, Warning or Info."""

    severity: str
    node: str
    message: str
    shape: str


@dataclass(frozen=True)
class Progress:
    """Where a run stands; `done` and `nodes_done` include the chunks reused from an earlier run."""

    chunks: int
    done: int
    reused: int
    nodes: int
    nodes_done: int
    warnings: int
    violations: int
    elapsed: float

    @property
    def seconds_left(self) -> float | None:
        """A guess from the chunks computed in this run, or None before the first one."""
        computed = self.done - self.reused
        if computed <= 0:
            return None
        return self.elapsed / computed * (self.chunks - self.done)


class _Checker:
    """The whole graph and shapes, loaded once, able to check any subset of the focus nodes."""

    def __init__(self, data: Graph, shapes: Graph):
        self.validator = Validator(
            DataGraph.from_rdflib(data),
            shacl_graph=load_from_source(shapes, rdf_format=None, multigraph=False, do_owl_imports=False),
            options={"inference": "none"},
        )
        self.executor = self.validator.make_executor()
        self.graph = self.validator.data_graph
        self.shapes = list(self.validator.shacl_graph.shapes)
        self.focus = [set(shape.focus_nodes(self.graph)) for shape in self.shapes]

    def nodes(self) -> list:
        every = set().union(*self.focus) if self.focus else set()
        return sorted(every, key=lambda n: (isinstance(n, Literal), str(n), str(getattr(n, "datatype", None))))

    def check(self, nodes) -> list[Finding]:
        keep = set(nodes)
        reports = []
        for shape, focus in zip(self.shapes, self.focus, strict=True):
            chosen = [node for node in focus if node in keep]
            if chosen:
                reports.extend(shape.validate(self.executor, self.graph, focus=chosen)[1])
        report, _ = self.validator.create_validation_report(self.validator.shacl_graph, not reports, reports)
        found = []
        for result in report.subjects(RDF.type, SH.ValidationResult):
            message = report.value(result, SH.resultMessage)
            found.append(
                Finding(
                    str(report.value(result, SH.resultSeverity)).removeprefix(str(SH)),
                    str(report.value(result, SH.focusNode)),
                    str(message).splitlines()[0] if message else "",
                    str(report.value(result, SH.sourceShape)).removeprefix(SHAPES_NS),
                )
            )
        return sorted(found)


_WORKER: _Checker | None = None


def _start_worker(data_path: str, shapes_path: str, prefixes: list[tuple[str, str]]) -> None:
    global _WORKER
    data, shapes = Graph().parse(data_path, format="nt"), Graph().parse(shapes_path, format="nt")
    for graph in (data, shapes):
        for prefix, namespace in prefixes:  # messages name nodes by prefix, so the workers need the same ones
            graph.bind(prefix, namespace, override=True)
    _WORKER = _Checker(data, shapes)


def _check_in_worker(index: int, nodes: list) -> tuple[int, list[Finding]]:
    assert _WORKER is not None
    return index, _WORKER.check(nodes)


def _digest(graph: Graph) -> str:
    """A hash of a graph's triples that does not depend on blank node labels."""
    plain, blank = [], Graph()
    for triple in graph:
        if any(isinstance(term, BNode) for term in triple):
            blank.add(triple)
        else:
            plain.append(" ".join(term.n3() for term in triple))
    digest = hashlib.sha256()
    for line in sorted(plain):
        digest.update(line.encode())
        digest.update(b"\n")
    digest.update(str(to_isomorphic(blank).graph_digest()).encode())
    return digest.hexdigest()


def _key(data: Graph, shapes: Graph, chunk: int) -> str:
    return hashlib.sha256(f"{pyshacl.__version__}|{chunk}|{_digest(data)}|{_digest(shapes)}".encode()).hexdigest()


def _write(path: Path, content: str) -> None:
    """Write through a temporary name so that a stop never leaves half a file."""
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(content, encoding="utf-8", newline="\n")
    os.replace(temporary, path)


def _kept(path: Path, size: int) -> list[Finding] | None:
    try:
        stored = json.loads(path.read_text(encoding="utf-8"))
        if stored["nodes"] == size:
            return [Finding(*item) for item in stored["findings"]]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def check_graph(
    data: Graph,
    shapes: Graph,
    *,
    work: Path | None = None,
    jobs: int = 1,
    chunk: int = CHUNK,
    progress: Callable[[Progress], None] | None = None,
) -> list[Finding]:
    """Return every finding of `shapes` on `data`, sorted.

    `work` keeps finished chunks so that a stopped run resumes; without it nothing outlives the call.
    `jobs` worker processes check chunks at the same time. `progress` is called when the run starts
    and after every chunk, in the calling process.
    """
    if chunk < 1 or jobs < 1:
        raise ValueError("chunk and jobs are at least 1")
    started = time.monotonic()
    checker = _Checker(data, shapes)
    nodes = checker.nodes()
    chunks = [nodes[start : start + chunk] for start in range(0, len(nodes), chunk)]

    scratch = None
    if work is None:
        scratch = tempfile.TemporaryDirectory()
        work = Path(scratch.name)
    try:
        key = _key(data, shapes, chunk)
        manifest = work / "manifest.json"
        try:
            same = json.loads(manifest.read_text(encoding="utf-8")) == {"key": key, "chunk": chunk}
        except (OSError, ValueError):
            same = False
        if not same:
            work.mkdir(parents=True, exist_ok=True)
            for name in ("manifest.json", "data.nt", "shapes.nt", "chunk-*.json", "*.tmp"):
                for old in work.glob(name):  # only our own files: the folder may hold others
                    old.unlink()
            _write(manifest, json.dumps({"key": key, "chunk": chunk}))

        results: dict[int, list[Finding]] = {}
        for index, part in enumerate(chunks):
            kept = _kept(work / f"chunk-{index:05}.json", len(part))
            if kept is not None:
                results[index] = kept
        reused = len(results)

        def report() -> None:
            if progress is None:
                return
            found = [f for items in results.values() for f in items]
            progress(
                Progress(
                    chunks=len(chunks),
                    done=len(results),
                    reused=reused,
                    nodes=len(nodes),
                    nodes_done=sum(len(chunks[i]) for i in results),
                    warnings=sum(f.severity == "Warning" for f in found),
                    violations=sum(f.severity != "Warning" for f in found),
                    elapsed=time.monotonic() - started,
                )
            )

        def record(index: int, found: list[Finding]) -> None:
            results[index] = found
            body = {"nodes": len(chunks[index]), "findings": [astuple(f) for f in found]}
            _write(work / f"chunk-{index:05}.json", json.dumps(body))
            report()

        report()
        pending = [index for index in range(len(chunks)) if index not in results]
        if pending and jobs > 1:
            data_path, shapes_path = work / "data.nt", work / "shapes.nt"
            for graph, path in ((data, data_path), (shapes, shapes_path)):
                _write(path, graph.serialize(format="nt"))
            with ProcessPoolExecutor(
                max_workers=min(jobs, len(pending)),
                initializer=_start_worker,
                initargs=(
                    str(data_path),
                    str(shapes_path),
                    [(p, str(n)) for g in (data, shapes) for p, n in g.namespaces()],
                ),
            ) as pool:
                futures = [pool.submit(_check_in_worker, index, chunks[index]) for index in pending]
                try:
                    for future in as_completed(futures):
                        record(*future.result())
                except BrokenProcessPool as error:
                    raise WorkerError(f"a worker process stopped ({error}); finished chunks are kept") from error
                except BaseException:
                    for future in futures:
                        future.cancel()
                    raise
        else:
            for index in pending:
                record(index, checker.check(chunks[index]))
        return sorted(f for items in results.values() for f in items)
    finally:
        if scratch is not None:
            scratch.cleanup()
