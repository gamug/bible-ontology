"""TASK-123: int8 vectors with a fake encoder; the real model is never loaded or downloaded (WI-032)."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from bible_ontology import retrieval_vectors as rv

try:
    import numpy as np
except ImportError:  # CI never installs the optional group
    np = None
try:
    import pyarrow.parquet as pq
except ImportError:
    pq = None

DIM = rv.DIM


def make_rows(folder: Path, classes: dict[str, int]) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for name, count in classes.items():
        lines = [
            json.dumps(
                {"id": f"{name}{i:03d}", "class": name, "iri": f"http://e/{name}/{i}", "text": f"text {name} {i}"}
            )
            for i in range(count)
        ]
        (folder / f"{name}.jsonl").write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")


class FakeEncoder:
    """Deterministic unit vectors from the text; records every text it was asked to encode."""

    def __init__(self, stop_after=None):
        self.seen: list[str] = []
        self.stop_after = stop_after

    def __call__(self, texts):
        if self.stop_after is not None and len(self.seen) >= self.stop_after:
            raise KeyboardInterrupt
        self.seen.extend(texts)
        out = []
        for text in texts:
            raw = hashlib.sha256(text.encode()).digest()
            vec = [(raw[i % 32] - 127.5) / 127.5 + (i % 7) * 0.01 for i in range(DIM)]
            norm = sum(v * v for v in vec) ** 0.5
            out.append([v / norm for v in vec])
        return out


class PinTests(unittest.TestCase):
    def test_pins_are_full_hashes(self):
        self.assertRegex(rv.MODEL_REVISION, r"^[0-9a-f]{40}$")
        for name, digest in rv.FILE_SHA256.items():
            self.assertRegex(digest, r"^[0-9a-f]{64}$", name)

    def test_verify_file_accepts_and_refuses(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "f.bin"
            path.write_bytes(b"abc")
            rv.verify_file(path, hashlib.sha256(b"abc").hexdigest())
            with self.assertRaises(rv.VectorError) as ctx:
                rv.verify_file(path, "0" * 64)
            self.assertIn("SHA-256", str(ctx.exception))

    def test_prefix(self):
        self.assertEqual(rv.PREFIX, "passage: ")


class ProfileTests(unittest.TestCase):
    def test_parse_profile_counts_nodes_by_provider(self):
        events = [
            {"cat": "Session", "name": "model_loading_uri", "args": {}},
            {
                "cat": "Node",
                "name": "a_kernel_time",
                "args": {"op_name": "MatMul", "provider": "CUDAExecutionProvider"},
            },
            {
                "cat": "Node",
                "name": "b_kernel_time",
                "args": {"op_name": "MatMulInteger", "provider": "CPUExecutionProvider"},
            },
            {
                "cat": "Node",
                "name": "c_kernel_time",
                "args": {"op_name": "MatMulInteger", "provider": "CPUExecutionProvider"},
            },
            {"cat": "Node", "name": "c_fence_before", "args": {"op_name": "MatMulInteger"}},
        ]
        report = rv.parse_profile(events)
        self.assertEqual(report["CUDAExecutionProvider"], {"MatMul": 1})
        self.assertEqual(report["CPUExecutionProvider"], {"MatMulInteger": 2})

    def test_describe_fallback_names_cpu_layers(self):
        text = rv.describe_fallback(
            {"CUDAExecutionProvider": {"MatMul": 5}, "CPUExecutionProvider": {"MatMulInteger": 2}}
        )
        self.assertIn("2 layers", text)
        self.assertIn("MatMulInteger", text)
        self.assertEqual(rv.describe_fallback({"CUDAExecutionProvider": {"MatMul": 1}}), "all 1 layers run on CUDA")


class GpuBuildTests(unittest.TestCase):
    def test_missing_cuda_provider_fails_clearly(self):
        with self.assertRaises(rv.VectorError) as ctx:
            rv.require_cuda(["CPUExecutionProvider"])
        self.assertIn("onnxruntime-gpu", str(ctx.exception))
        rv.require_cuda(["CUDAExecutionProvider", "CPUExecutionProvider"])


@unittest.skipIf(np is None, "numpy is in the optional group; install it to run this test")
class PoolingTests(unittest.TestCase):
    def test_mean_pool_ignores_padding_then_l2(self):
        hidden = np.array([[[1.0, 0.0], [3.0, 0.0], [100.0, 100.0]]])
        mask = np.array([[1, 1, 0]])
        out = rv.pool_and_normalise(hidden, mask)
        self.assertTrue(np.allclose(out, [[1.0, 0.0]]))
        hidden = np.array([[[3.0, 4.0], [3.0, 4.0]]])
        out = rv.pool_and_normalise(hidden, np.array([[1, 1]]))
        self.assertTrue(np.allclose(out, [[0.6, 0.8]]))

    def test_int8_scaling_uses_ranges(self):
        lo, hi = np.array([0.0, -1.0, 2.0]), np.array([1.0, 1.0, 2.0])
        q = rv.scale_int8(np.array([[0.0, -1.0, 2.0], [1.0, 1.0, 2.0], [0.5, 0.0, 2.0]]), lo, hi)
        self.assertEqual(q.dtype, np.int8)
        self.assertEqual(q.tolist(), [[-127, -127, 0], [127, 127, 0], [0, 0, 0]])
        clipped = rv.scale_int8(np.array([[5.0, -9.0, 2.0]]), lo, hi)
        self.assertEqual(clipped.tolist(), [[127, -127, 0]])

    def test_int8_scaling_rounds_to_nearest(self):
        q = rv.scale_int8(np.array([[(127 + 76.6) / 254]]), np.array([0.0]), np.array([1.0]))
        self.assertEqual(q.tolist(), [[77]])


@unittest.skipIf(np is None, "numpy is in the optional group; install it to run this test")
class FloatCacheTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.rows = self.root / "rows"
        self.out = self.root / "out"
        make_rows(self.rows, {"Topic": 5})

    def tearDown(self):
        self._tmp.cleanup()

    def test_encodes_prefixed_text_in_batches(self):
        enc = FakeEncoder()
        rv.encode_class("Topic", rv.read_rows(self.rows / "Topic.jsonl"), self.out, enc, batch_size=2)
        self.assertEqual(enc.seen[0], "passage: text Topic 0")
        self.assertEqual(len(enc.seen), 5)
        self.assertEqual(rv.load_floats("Topic", self.out).shape, (5, DIM))

    @unittest.skipIf(np is None, "numpy is an optional dependency")
    def test_non_finite_values_are_refused_before_ranges(self):
        for bad in (float("nan"), float("inf")):

            def encoder(texts, bad=bad):
                return [[bad] + [0.0] * (DIM - 1) for _ in texts]

            with self.assertRaisesRegex(rv.VectorError, "NaN or infinite"):
                rv.encode_class("Topic", rv.read_rows(self.rows / "Topic.jsonl"), self.out, encoder, batch_size=2)
            self.assertFalse((self.out / "ranges.json").exists())
            self.assertEqual(rv.float_path("Topic", self.out).stat().st_size, 0)  # nothing from the bad batch is kept

    def test_stop_keeps_finished_batches_and_rerun_skips_them(self):
        rows = rv.read_rows(self.rows / "Topic.jsonl")
        first = FakeEncoder(stop_after=4)
        with self.assertRaises(KeyboardInterrupt):
            rv.encode_class("Topic", rows, self.out, first, batch_size=2)
        self.assertEqual(len(first.seen), 4)
        second = FakeEncoder()
        rv.encode_class("Topic", rows, self.out, second, batch_size=2)
        self.assertEqual(second.seen, ["passage: text Topic 4"])
        third = FakeEncoder()
        rv.encode_class("Topic", rows, self.out, third, batch_size=2)
        self.assertEqual(third.seen, [])

    def test_torn_tail_after_a_crash_is_cut_back(self):
        rows = rv.read_rows(self.rows / "Topic.jsonl")
        with self.assertRaises(KeyboardInterrupt):
            rv.encode_class("Topic", rows, self.out, FakeEncoder(stop_after=2), batch_size=2)
        with open(rv.float_path("Topic", self.out), "ab") as handle:
            handle.write(b"\x00" * (20 * DIM * 4))  # far more than the remaining batches overwrite
        enc = FakeEncoder()
        rv.encode_class("Topic", rows, self.out, enc, batch_size=2)
        self.assertEqual(len(enc.seen), 3)
        self.assertEqual(rv.load_floats("Topic", self.out).shape, (5, DIM))
        self.assertEqual(rv.float_path("Topic", self.out).stat().st_size, 5 * DIM * 4)

    def test_changed_model_revision_restarts_the_class(self):
        rows = rv.read_rows(self.rows / "Topic.jsonl")
        rv.encode_class("Topic", rows, self.out, FakeEncoder(), batch_size=2)
        enc = FakeEncoder()
        with mock.patch.object(rv, "MODEL_REVISION", "0" * 40):
            rv.encode_class("Topic", rows, self.out, enc, batch_size=2)
        self.assertEqual(len(enc.seen), 5)

    def test_changed_rows_restart_the_class(self):
        rows = rv.read_rows(self.rows / "Topic.jsonl")
        rv.encode_class("Topic", rows, self.out, FakeEncoder(), batch_size=2)
        rows[0]["text"] = "changed"
        enc = FakeEncoder()
        rv.encode_class("Topic", rows, self.out, enc, batch_size=2)
        self.assertEqual(len(enc.seen), 5)


@unittest.skipIf(np is None or pq is None, "numpy and pyarrow are in the optional group; install them to run this test")
class RunTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.rows = self.root / "rows"
        self.out = self.root / "out"
        make_rows(self.rows, {"Topic": 5, "TBox": 3, "AiDescription": 0})

    def tearDown(self):
        self._tmp.cleanup()

    def test_one_parquet_per_nonempty_class_and_ranges(self):
        enc = FakeEncoder()
        report = rv.run(self.rows, self.out, enc, batch_size=2)
        self.assertEqual(report["empty"], ["AiDescription", "SearchTopic"])
        self.assertFalse((self.out / "AiDescription.parquet").exists())
        table = pq.read_table(self.out / "Topic.parquet")
        self.assertEqual(table.column_names, ["id", "iri", "text", "vector"])
        self.assertEqual(table.num_rows, 5)
        vec = table.column("vector").to_pylist()[0]
        self.assertEqual(len(vec), DIM)
        self.assertTrue(all(-127 <= v <= 127 for v in vec))
        self.assertEqual(table.column("text").to_pylist()[0], "text Topic 0")  # no prefix in the file
        ranges = json.loads((self.out / "ranges.json").read_text(encoding="utf-8"))
        self.assertEqual(len(ranges["min"]), DIM)
        self.assertEqual(ranges["dimension"], DIM)
        self.assertEqual(ranges["rows"], {"Topic": 5, "TBox": 3})
        self.assertEqual(ranges["model_revision"], rv.MODEL_REVISION)

    def test_ranges_cover_every_class(self):
        rv.run(self.rows, self.out, FakeEncoder(), batch_size=2)
        ranges = json.loads((self.out / "ranges.json").read_text(encoding="utf-8"))
        every = np.vstack([rv.load_floats(c, self.out) for c in ("Topic", "TBox")])
        self.assertTrue(np.allclose(ranges["min"], every.min(axis=0)))
        self.assertTrue(np.allclose(ranges["max"], every.max(axis=0)))

    def test_rerun_encodes_nothing_and_keeps_files(self):
        rv.run(self.rows, self.out, FakeEncoder(), batch_size=2)
        before = (self.out / "Topic.parquet").read_bytes()
        enc = FakeEncoder()
        rv.run(self.rows, self.out, enc, batch_size=3)
        self.assertEqual(enc.seen, [])
        self.assertEqual((self.out / "Topic.parquet").read_bytes(), before)
        self.assertEqual([p.name for p in self.out.glob(".*.tmp")], [])

    def test_changed_ranges_rewrite_the_other_classes_files(self):
        rv.run(self.rows, self.out, FakeEncoder(), batch_size=2)
        before = (self.out / "Topic.parquet").read_bytes()
        make_rows(self.rows, {"TBox": 3})
        path = self.rows / "TBox.jsonl"
        path.write_text(path.read_text(encoding="utf-8").replace("text TBox", "other words"), encoding="utf-8")
        rv.run(self.rows, self.out, FakeEncoder(), batch_size=2)
        self.assertNotEqual((self.out / "Topic.parquet").read_bytes(), before)

    def test_stop_then_rerun_matches_uninterrupted_run(self):
        with self.assertRaises(KeyboardInterrupt):
            rv.run(self.rows, self.out, FakeEncoder(stop_after=3), batch_size=2)
        rv.run(self.rows, self.out, FakeEncoder(), batch_size=2)
        other = self.root / "other"
        rv.run(self.rows, other, FakeEncoder(), batch_size=2)
        self.assertEqual((self.out / "Topic.parquet").read_bytes(), (other / "Topic.parquet").read_bytes())
        self.assertEqual((self.out / "ranges.json").read_bytes(), (other / "ranges.json").read_bytes())


class CliTests(unittest.TestCase):
    def test_missing_rows_folder_is_an_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(rv.main(["--rows", str(Path(tmp) / "none"), "--out", tmp]), 1)

    def test_batch_size_must_be_positive(self):
        with self.assertRaises(SystemExit):
            rv.main(["--batch-size", "0"])

    def test_batch_size_has_an_upper_cap(self):
        self.assertEqual(rv._batch_size(str(rv.MAX_BATCH)), rv.MAX_BATCH)
        with self.assertRaisesRegex(Exception, "at most"):
            rv._batch_size(str(rv.MAX_BATCH + 1))
        with self.assertRaises(SystemExit):
            rv.main(["--batch-size", str(rv.MAX_BATCH + 1)])

    def test_probe_with_an_injected_encoder_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(rv.main(["--probe", "--rows", tmp, "--out", tmp], encoder=FakeEncoder()), 1)


class TokenizersPinTest(unittest.TestCase):
    def test_tokenizers_stays_below_one(self):
        """tokenizers 1.0 removed Tokenizer.enable_truncation and enable_padding that OnnxEncoder calls."""
        import tomllib

        text = (Path(__file__).resolve().parent.parent / "pyproject.toml").read_text(encoding="utf-8")
        group = tomllib.loads(text)["dependency-groups"]["retrieval"]
        specs = [item for item in group if item.startswith("tokenizers")]
        self.assertEqual(len(specs), 1)
        from packaging.requirements import Requirement

        specifier = Requirement(specs[0]).specifier
        self.assertFalse(specifier.contains("1.0.0"))
        self.assertTrue(specifier.contains("0.23.3"))


class CudaRuntimePinTest(unittest.TestCase):
    def test_the_group_pins_the_cuda_12_build_and_ships_its_libraries(self):
        """onnxruntime-gpu 1.24+ needs CUDA 13 (driver 580+); the owner's driver supports CUDA 12.8."""
        import tomllib

        from packaging.requirements import Requirement

        text = (Path(__file__).resolve().parent.parent / "pyproject.toml").read_text(encoding="utf-8")
        group = {
            Requirement(item).name: Requirement(item) for item in tomllib.loads(text)["dependency-groups"]["retrieval"]
        }
        self.assertFalse(group["onnxruntime-gpu"].specifier.contains("1.24.0"))
        self.assertTrue(group["onnxruntime-gpu"].specifier.contains("1.22.0"))
        for name in (
            "nvidia-cuda-runtime-cu12",
            "nvidia-cublas-cu12",
            "nvidia-cudnn-cu12",
            "nvidia-cufft-cu12",
            "nvidia-curand-cu12",
            "nvidia-cuda-nvrtc-cu12",
            "nvidia-nvjitlink-cu12",
        ):
            self.assertIn(name, group)

    def test_the_encoder_preloads_the_libraries_before_checking_cuda(self):
        try:
            import numpy  # noqa: F401
            import tokenizers  # noqa: F401
        except ImportError:
            self.skipTest("numpy and tokenizers are not installed")
        calls = []
        fake = mock.Mock()
        fake.preload_dlls.side_effect = lambda: calls.append("preload")
        fake.get_available_providers.side_effect = lambda: calls.append("providers") or ["CPUExecutionProvider"]
        with mock.patch.dict("sys.modules", {"onnxruntime": fake}), self.assertRaises(rv.VectorError):
            rv.OnnxEncoder()
        self.assertEqual(calls, ["preload", "providers"])

    def test_cpu_mode_skips_cuda_and_uses_only_the_cpu_provider(self):
        seen = {}
        fake = mock.Mock()
        fake.InferenceSession.side_effect = lambda path, options, providers: seen.update(providers=providers)
        encoder = object.__new__(rv.OnnxEncoder)
        encoder._ort = fake
        encoder.model_path = "m.onnx"
        encoder.cpu = True
        encoder._session()
        self.assertEqual(seen["providers"], ["CPUExecutionProvider"])
        encoder.cpu = False
        encoder._session()
        self.assertEqual(seen["providers"], ["CUDAExecutionProvider", "CPUExecutionProvider"])

    def test_cpu_mode_does_not_preload_or_require_cuda(self):
        try:
            import numpy  # noqa: F401
            import tokenizers  # noqa: F401
        except ImportError:
            self.skipTest("numpy and tokenizers are not installed")
        fake = mock.Mock()
        fake.get_available_providers.return_value = ["CPUExecutionProvider"]
        with (
            mock.patch.dict("sys.modules", {"onnxruntime": fake}),
            mock.patch.object(rv, "download_model", side_effect=rv.VectorError("stop here")),
            self.assertRaises(rv.VectorError) as ctx,
        ):
            rv.OnnxEncoder(cpu=True)
        self.assertEqual(str(ctx.exception), "stop here")
        fake.preload_dlls.assert_not_called()


if __name__ == "__main__":
    unittest.main()
