"""int8 vectors for the retrieval dataset: multilingual-e5-base through ONNX Runtime on CUDA, one Parquet file per class (WI-032, FR-025).

The packages this step needs (onnxruntime-gpu, tokenizers, huggingface_hub, numpy, pyarrow) are in the optional
dependency group `retrieval`; CI never installs it, so every import of them is lazy and the tests use a fake encoder.

Owner decisions of 2026-12-23: the text is prefixed with `passage: `; the token vectors are mean-pooled over the
non-padding tokens, then the float vector is L2-normalised (the model card of `intfloat/multilingual-e5-base`
does the same); the int8 scaling uses per-dimension ranges over the whole corpus, computed from the cached float
vectors: q = round((v - min) / (max - min) * 254 - 127), so min maps to -127 and max to 127, and a consumer
decodes v = min + (q + 127) / 254 * (max - min). A layer the GPU cannot run falls back to the CPU and is reported.
"""

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

from bible_ontology import progress
from bible_ontology.retrieval_rows import CLASSES, DEFAULT_OUT

DIM = 768
PREFIX = "passage: "
MODEL_REPO = "Xenova/multilingual-e5-base"
# The commit of the model repository and the SHA-256 of the files, read from the public Hugging Face API
# (https://huggingface.co/api/models/Xenova/multilingual-e5-base?blobs=true) on 2026-12-23.
MODEL_REVISION = "1ec9243030a27d1a115d5c340572074c125b58b2"
MODEL_FILE = "onnx/model_int8.onnx"
TOKENIZER_FILE = "tokenizer.json"
FILE_SHA256 = {
    MODEL_FILE: "9ddfd8b45086dabc59a7e1bb00463225dace8954962418b240840f2153bc87da",  # gitleaks:allow (public SHA-256 pin, not a secret)
    TOKENIZER_FILE: "62c24cdc13d4c9952d63718d6c9fa4c287974249e16b7ade6d5a85e7bbb75626",  # gitleaks:allow (public SHA-256 pin, not a secret)
}
MAX_TOKENS = 512
DEFAULT_BATCH = 32
MAX_BATCH = 1024  # texts per model call; a larger batch only risks running out of GPU memory
DEFAULT_MODEL_DIR = Path(".cache") / "retrieval-model"
VECTORS_DIR = "vectors"
RANGES_NAME = "ranges.json"
OPTIONAL_HINT = "install the optional group: uv sync --locked --group retrieval"


class VectorError(Exception):
    """A step failure with a message for the owner (a pin mismatch, a missing GPU build, a missing package)."""


def _numpy():
    try:
        import numpy
    except ImportError as error:
        raise VectorError(f"numpy is missing; {OPTIONAL_HINT}") from error
    return numpy


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f".{path.name}.tmp")
    temp.write_bytes(data)
    os.replace(temp, path)


def verify_file(path, expected: str) -> None:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    if digest.hexdigest() != expected:
        raise VectorError(f"SHA-256 of {path} is {digest.hexdigest()}, the pin says {expected}")


def download_model(model_dir=DEFAULT_MODEL_DIR) -> tuple[Path, Path]:
    """Download the pinned int8 model and tokenizer (no token, public files) and verify their SHA-256."""
    try:
        from huggingface_hub import hf_hub_download
    except ImportError as error:
        raise VectorError(f"huggingface_hub is missing; {OPTIONAL_HINT}") from error
    paths = []
    for name, expected in FILE_SHA256.items():
        path = Path(hf_hub_download(MODEL_REPO, name, revision=MODEL_REVISION, local_dir=str(model_dir), token=False))
        verify_file(path, expected)
        paths.append(path)
    return paths[0], paths[1]


def require_cuda(providers) -> None:
    if "CUDAExecutionProvider" not in providers:
        raise VectorError(
            "ONNX Runtime has no CUDAExecutionProvider: the GPU build is not installed or not usable "
            f"(providers: {', '.join(providers) or 'none'}). Install `onnxruntime-gpu` (not `onnxruntime`) with "
            f"the CUDA libraries it needs; {OPTIONAL_HINT}"
        )


def parse_profile(events) -> dict[str, dict[str, int]]:
    """{provider: {op type: count}} from the events of an ONNX Runtime profile (one kernel_time event per node run)."""
    report: dict[str, dict[str, int]] = {}
    for event in events:
        if event.get("cat") != "Node" or not str(event.get("name", "")).endswith("_kernel_time"):
            continue
        args = event.get("args") or {}
        ops = report.setdefault(args.get("provider", "unknown"), {})
        ops[args.get("op_name", "unknown")] = ops.get(args.get("op_name", "unknown"), 0) + 1
    return report


def describe_fallback(report: dict[str, dict[str, int]]) -> str:
    """One line for the owner: how many layers run on the CPU and which kinds."""
    cpu = report.get("CPUExecutionProvider", {})
    cuda = sum(report.get("CUDAExecutionProvider", {}).values())
    if not cpu:
        return f"all {cuda} layers run on CUDA"
    kinds = ", ".join(f"{op} x{count}" for op, count in sorted(cpu.items()))
    return f"{sum(cpu.values())} layers fall back to the CPU ({kinds}); {cuda} layers run on CUDA"


def pool_and_normalise(hidden, mask):
    """Mean over the non-padding tokens, then L2 normalisation (float32, shape batch x dimension)."""
    np = _numpy()
    hidden = np.asarray(hidden, dtype=np.float32)
    weights = np.asarray(mask, dtype=np.float32)[:, :, None]
    mean = (hidden * weights).sum(axis=1) / np.maximum(weights.sum(axis=1), 1e-9)
    return mean / np.maximum(np.linalg.norm(mean, axis=1, keepdims=True), 1e-12)


def scale_int8(vectors, lo, hi):
    """Per-dimension int8 scaling with the corpus ranges; a dimension with no spread is 0."""
    np = _numpy()
    lo, hi = np.asarray(lo, dtype=np.float64), np.asarray(hi, dtype=np.float64)
    span = hi - lo
    unit = np.where(span > 0, (np.asarray(vectors, dtype=np.float64) - lo) / np.where(span > 0, span, 1.0), 0.5)
    return np.clip(np.rint(unit * 254 - 127), -127, 127).astype(np.int8)


class OnnxEncoder:
    """The real encoder: tokenizer + int8 ONNX model on CUDA. Never built by the tests."""

    def __init__(self, model_dir=DEFAULT_MODEL_DIR, cpu=False):
        np = _numpy()
        try:
            import onnxruntime
            from tokenizers import Tokenizer
        except ImportError as error:
            raise VectorError(f"{error.name} is missing; {OPTIONAL_HINT}") from error
        self._np = np
        self._ort = onnxruntime
        self.cpu = cpu
        if not cpu:
            preload = getattr(onnxruntime, "preload_dlls", None)
            if preload is not None:
                preload()  # finds the CUDA and cuDNN libraries of the nvidia-* packages in the environment
            require_cuda(onnxruntime.get_available_providers())
        self.model_path, tokenizer_path = download_model(model_dir)
        self.tokenizer = Tokenizer.from_file(str(tokenizer_path))
        self.tokenizer.enable_truncation(max_length=MAX_TOKENS)
        self.tokenizer.enable_padding(pad_id=self.tokenizer.token_to_id("<pad>"), pad_token="<pad>")
        self.session = self._session()
        if not cpu:
            require_cuda(self.session.get_providers())

    def _session(self, profile_prefix=None):
        options = self._ort.SessionOptions()
        if profile_prefix:
            options.enable_profiling = True
            options.profile_file_prefix = profile_prefix
        providers = ["CPUExecutionProvider"] if self.cpu else ["CUDAExecutionProvider", "CPUExecutionProvider"]
        return self._ort.InferenceSession(str(self.model_path), options, providers=providers)

    def _run(self, session, texts):
        np = self._np
        encodings = self.tokenizer.encode_batch(list(texts))
        feed = {
            "input_ids": np.array([e.ids for e in encodings], dtype=np.int64),
            "attention_mask": np.array([e.attention_mask for e in encodings], dtype=np.int64),
        }
        if any(i.name == "token_type_ids" for i in session.get_inputs()):
            feed["token_type_ids"] = np.zeros_like(feed["input_ids"])
        hidden = session.run(None, feed)[0]
        return pool_and_normalise(hidden, feed["attention_mask"])

    def __call__(self, texts):
        return self._run(self.session, texts)

    def probe(self, profile_dir=DEFAULT_MODEL_DIR) -> dict[str, dict[str, int]]:
        """Run a tiny batch under the ONNX Runtime profiler and report which layers ran on which provider."""
        profile_dir = Path(profile_dir)
        profile_dir.mkdir(parents=True, exist_ok=True)
        session = self._session(str(profile_dir / "ort-profile"))
        self._run(session, [PREFIX + "probe", PREFIX + "a second, longer probe text"])
        path = Path(session.end_profiling())
        try:
            return parse_profile(json.loads(path.read_text(encoding="utf-8")))
        finally:
            path.unlink(missing_ok=True)


def read_rows(path) -> list[dict]:
    path = Path(path)
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def fingerprint(rows) -> str:
    digest = hashlib.sha256(f"{MODEL_REVISION}\n{DIM}\n{PREFIX}\n".encode())
    for row in rows:
        digest.update(f"{row['id']}\t{row['iri']}\t{row['text']}\n".encode())
    return digest.hexdigest()


def float_path(name: str, out) -> Path:
    return Path(out) / VECTORS_DIR / f"{name}.f32"


def _meta_path(name: str, out) -> Path:
    return Path(out) / VECTORS_DIR / f"{name}.json"


def _load_meta(name: str, out) -> dict:
    try:
        meta = json.loads(_meta_path(name, out).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return meta if isinstance(meta, dict) else {}


def load_floats(name: str, out):
    """The cached float vectors of a class as a read-only memory map (rows x DIM)."""
    np = _numpy()
    path = float_path(name, out)
    size = path.stat().st_size // (4 * DIM)
    return np.memmap(path, dtype="<f4", mode="r", shape=(size, DIM)) if size else np.zeros((0, DIM), dtype="<f4")


def _bar(total: int, done: int, desc: str):
    if not progress.enabled():
        return None
    return progress._bar(total=total, initial=done, desc=desc, unit="row")


def encode_class(name: str, rows: list[dict], out, encoder, batch_size: int) -> None:
    """Encode the rows not yet in the float cache, one committed batch at a time (a stop keeps finished batches)."""
    np = _numpy()
    print_ = fingerprint(rows)
    meta = _load_meta(name, out)
    path = float_path(name, out)
    done = meta.get("done", 0) if meta.get("fingerprint") == print_ else 0
    path.parent.mkdir(parents=True, exist_ok=True)
    if done and (not path.is_file() or path.stat().st_size < done * DIM * 4):
        done = 0
    mode = "r+b" if done else "wb"
    if not done:
        _meta_path(name, out).unlink(missing_ok=True)
    bar = _bar(len(rows), done, f"[vectors] {name}")
    try:
        with open(path, mode) as handle:
            handle.truncate(done * DIM * 4)  # cut bytes written after the last recorded batch
            handle.seek(done * DIM * 4)
            for start in range(done, len(rows), batch_size):
                batch = rows[start : start + batch_size]
                vectors = np.asarray(encoder([PREFIX + row["text"] for row in batch]), dtype="<f4")
                if vectors.shape != (len(batch), DIM):
                    raise VectorError(f"the encoder returned shape {vectors.shape}, expected {(len(batch), DIM)}")
                if not np.isfinite(vectors).all():
                    raise VectorError("the encoder returned NaN or infinite values; nothing was written for this batch")
                handle.write(vectors.tobytes())
                handle.flush()
                os.fsync(handle.fileno())
                done = start + len(batch)
                _atomic_write_bytes(
                    _meta_path(name, out), json.dumps({"fingerprint": print_, "done": done}).encode("utf-8")
                )
                if bar is not None:
                    bar.update(len(batch))
    finally:
        if bar is not None:
            bar.close()


def compute_ranges(names: list[str], out) -> tuple:
    """Per-dimension (min, max) over the float caches of all given classes."""
    np = _numpy()
    lo = np.full(DIM, np.inf, dtype=np.float64)
    hi = np.full(DIM, -np.inf, dtype=np.float64)
    for name in names:
        floats = load_floats(name, out)
        for start in range(0, len(floats), 4096):
            block = np.asarray(floats[start : start + 4096], dtype=np.float64)
            lo, hi = np.minimum(lo, block.min(axis=0)), np.maximum(hi, block.max(axis=0))
    return lo, hi


def _write_parquet(name: str, rows: list[dict], out, lo, hi) -> None:
    np = _numpy()
    try:
        import pyarrow as pa
        import pyarrow.parquet as pq
    except ImportError as error:
        raise VectorError(f"pyarrow is missing; {OPTIONAL_HINT}") from error
    floats = load_floats(name, out)
    ints = np.concatenate([scale_int8(floats[s : s + 4096], lo, hi) for s in range(0, len(floats), 4096)])
    table = pa.table(
        {
            "id": pa.array([r["id"] for r in rows], type=pa.string()),
            "iri": pa.array([r["iri"] for r in rows], type=pa.string()),
            "text": pa.array([r["text"] for r in rows], type=pa.string()),
            "vector": pa.FixedSizeListArray.from_arrays(pa.array(ints.ravel(), type=pa.int8()), DIM),
        }
    )
    target = Path(out) / f"{name}.parquet"
    temp = target.with_name(f".{target.name}.tmp")
    pq.write_table(table, temp)
    os.replace(temp, target)


def run(rows_dir, out, encoder, batch_size: int = DEFAULT_BATCH) -> dict:
    """Encode every non-empty class, compute the corpus ranges, write one Parquet file per class and `ranges.json`."""
    rows_dir, out = Path(rows_dir), Path(out)
    classes = {name: read_rows(rows_dir / f"{name}.jsonl") for name in CLASSES}
    empty = [name for name, rows in classes.items() if not rows]
    present = [name for name in CLASSES if classes[name]]
    for name in empty:
        (out / f"{name}.parquet").unlink(missing_ok=True)
    for name in present:
        encode_class(name, classes[name], out, encoder, batch_size)
    report = {"counts": {name: len(classes[name]) for name in present}, "empty": empty}
    if not present:
        return report
    lo, hi = compute_ranges(present, out)
    ranges = {
        "dimension": DIM,
        "model": MODEL_REPO,
        "model_file": MODEL_FILE,
        "model_revision": MODEL_REVISION,
        "model_sha256": FILE_SHA256[MODEL_FILE],
        "prefix": PREFIX,
        "pooling": "mean over non-padding tokens, then L2 normalisation",
        "scaling": "q = round((v - min) / (max - min) * 254 - 127); v = min + (q + 127) / 254 * (max - min)",
        "rows": report["counts"],
        "min": lo.tolist(),
        "max": hi.tolist(),
    }
    ranges_text = json.dumps(ranges, indent=1, sort_keys=True) + "\n"
    state_path = out / VECTORS_DIR / "state.json"
    try:
        state = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        state = {}
    new_state = {}
    for name in present:
        key = hashlib.sha256((fingerprint(classes[name]) + ranges_text).encode()).hexdigest()
        new_state[name] = key
        if state.get(name) != key or not (out / f"{name}.parquet").is_file():
            _write_parquet(name, classes[name], out, lo, hi)
        state[name] = key
        _atomic_write_bytes(state_path, json.dumps(state, sort_keys=True).encode("utf-8"))
    if not (out / RANGES_NAME).is_file() or (out / RANGES_NAME).read_text(encoding="utf-8") != ranges_text:
        _atomic_write_bytes(out / RANGES_NAME, ranges_text.encode("utf-8"))
    return report


def _batch_size(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("the batch size must be at least 1")
    if value > MAX_BATCH:
        raise argparse.ArgumentTypeError(f"the batch size must be at most {MAX_BATCH}")
    return value


def main(argv=None, encoder=None) -> int:
    parser = argparse.ArgumentParser(
        prog="bible_ontology.retrieval_vectors",
        description="Compute the int8 vectors of the retrieval dataset (WI-032).",
    )
    parser.add_argument("--rows", default=str(DEFAULT_OUT), help="the folder of the JSON-lines files of retrieval_rows")
    parser.add_argument("--out", default=str(DEFAULT_OUT), help="the folder for the Parquet files and ranges.json")
    parser.add_argument(
        "--batch-size", type=_batch_size, default=DEFAULT_BATCH, help=f"texts per model call (1 to {MAX_BATCH})"
    )
    parser.add_argument("--model-dir", default=str(DEFAULT_MODEL_DIR), help="where the pinned model files are kept")
    parser.add_argument(
        "--probe", action="store_true", help="load the model, run a tiny batch, report CPU fallback, stop"
    )
    args = parser.parse_args(argv)
    if args.probe and encoder is not None:
        print(
            "retrieval_vectors: --probe needs the real model; it cannot run with an injected encoder", file=sys.stderr
        )
        return 1
    if not args.probe and not Path(args.rows).is_dir():
        print(f"retrieval_vectors: {args.rows} is not a folder", file=sys.stderr)
        return 1
    progress.enable(sys.stderr.isatty())
    try:
        if encoder is None:
            encoder = OnnxEncoder(args.model_dir)
            print(f"retrieval_vectors: {describe_fallback(encoder.probe(args.model_dir))}", file=sys.stderr)
            if args.probe:
                return 0
        report = run(args.rows, args.out, encoder, args.batch_size)
    except VectorError as error:
        print(f"retrieval_vectors: {error}", file=sys.stderr)
        return 1
    for name, count in report["counts"].items():
        print(f"retrieval_vectors: {name}: {count:,} rows")
    for name in report["empty"]:
        print(f"retrieval_vectors: {name}: no rows, skipped (not built yet)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
