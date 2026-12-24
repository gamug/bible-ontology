"""Search the retrieval dataset: cosine similarity over the int8 vectors and a full-text lookup of names.

The folder holds one `<Class>.parquet` per class (columns id, iri, text, vector as int8 x 768), `ranges.json`
(the per-dimension min and max the vectors were scaled with) and, optionally, `index.sqlite` (FTS5 table `names`).
"""

import contextlib
import importlib
import json
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from bible_ontology.retrieval_rows import CLASSES

QUERY_PREFIX = "query: "
OPTIONAL_HINT = "install the optional group: uv sync --locked --group retrieval"


class SearchError(Exception):
    """A failure with a message for the owner (a missing folder or file, a missing package)."""


@dataclass(frozen=True)
class Hit:
    score: float
    id: str
    iri: str
    text: str


@dataclass(frozen=True)
class NameHit:
    label: str
    kind: str
    iri: str
    entity_iri: str


def _optional(name: str):
    try:
        return importlib.import_module(name)
    except ImportError as error:
        raise SearchError(f"{name} is missing; {OPTIONAL_HINT}") from error


class Retriever:
    def __init__(self, folder, encoder):
        np = _optional("numpy")
        pq = _optional("pyarrow.parquet")

        self._np = np
        self._encoder = encoder
        self._folder = Path(folder)
        if not self._folder.is_dir():
            raise SearchError(f"the retrieval folder does not exist: {self._folder}")
        ranges_path = self._folder / "ranges.json"
        if not ranges_path.is_file():
            raise SearchError(f"ranges.json is missing in {self._folder}")
        try:
            ranges = json.loads(ranges_path.read_text(encoding="utf-8"))
            lo = np.asarray(ranges["min"], dtype=np.float32)
            hi = np.asarray(ranges["max"], dtype=np.float32)
        except (ValueError, KeyError, TypeError) as error:
            raise SearchError(f"ranges.json is not valid: {error}") from error
        if lo.ndim != 1 or lo.shape != hi.shape:
            raise SearchError("ranges.json is not valid: min and max must be lists of the same length")
        self._width = int(lo.size)
        self._classes: dict[str, dict] = {}
        for name in CLASSES:
            path = self._folder / f"{name}.parquet"
            if not path.is_file():
                continue
            try:
                table = pq.read_table(path)
                column = table.column("vector").combine_chunks()
                width = column.type.list_size
                if width != self._width:
                    raise SearchError(f"{path.name} has vectors of {width} values, ranges.json has {self._width}")
                q = np.asarray(column.values.to_numpy(zero_copy_only=False), dtype=np.float32).reshape(-1, width)
                matrix = (lo + (q + 127.0) / 254.0 * (hi - lo)).astype(np.float32)
                self._classes[name] = {
                    "matrix": matrix,
                    "norms": np.linalg.norm(matrix, axis=1).astype(np.float32),
                    "id": table.column("id").to_pylist(),
                    "iri": table.column("iri").to_pylist(),
                    "text": table.column("text").to_pylist(),
                }
            except SearchError:
                raise
            except Exception as error:
                raise SearchError(f"{path.name} could not be read: {type(error).__name__}: {error}") from error
        if not self._classes:
            raise SearchError(f"no Parquet file of a known class in {self._folder}")

    @property
    def encoder(self):
        return self._encoder

    @encoder.setter
    def encoder(self, encoder) -> None:
        self._encoder = encoder

    @property
    def counts(self) -> dict[str, int]:
        return {name: len(data["id"]) for name, data in self._classes.items()}

    def search(self, question: str, top: int = 3) -> dict[str, list[Hit]]:
        if not question or not question.strip():
            return {}
        np = self._np
        batch = self._encoder([QUERY_PREFIX + question])
        query = np.asarray(batch, dtype=np.float32).reshape(-1)
        if query.size != self._width:
            raise SearchError(f"the encoder gave {query.size} values, the dataset has {self._width}")
        query_norm = float(np.linalg.norm(query))
        result: dict[str, list[Hit]] = {}
        for name, data in self._classes.items():
            dots = data["matrix"] @ query
            denominator = data["norms"] * query_norm
            scores = np.divide(dots, denominator, out=np.zeros_like(dots), where=denominator > 0)
            count = min(max(top, 0), len(scores))
            if count == 0:
                result[name] = []
                continue
            picked = np.lexsort((np.arange(len(scores)), -scores))[:count]  # ties keep the file order
            result[name] = [
                Hit(float(scores[i]), data["id"][i], data["iri"][i], data["text"][i]) for i in picked.tolist()
            ]
        return result

    def names(self, question: str, limit: int = 5) -> list[NameHit]:
        words = [w for w in re.split(r"\W+", question or "") if w]
        path = self._folder / "index.sqlite"
        if not words or limit <= 0 or not path.is_file():
            return []
        match = " OR ".join(f'"{w}"' for w in words)
        sql = (
            "SELECT labelEn, translatedName, originalText, kind, iri, entity_iri FROM names "
            "WHERE names MATCH ? ORDER BY rank LIMIT ?"
        )
        try:
            with contextlib.closing(sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)) as db:
                rows = db.execute(sql, (match, limit)).fetchall()
        except sqlite3.Error as error:
            raise SearchError(
                f"the name index could not be read ({error}); rebuild it with bible_ontology.retrieval_index"
            ) from error
        return [
            NameHit(label or translated or original or "", kind, iri, entity)
            for label, translated, original, kind, iri, entity in rows
        ]
