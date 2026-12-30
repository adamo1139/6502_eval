import contextlib
import importlib
import io
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

import batch
import leaderboard

ev = importlib.import_module("6502eval")


class BatchTests(unittest.TestCase):
    def test_parallel_runs(self):
        barrier = threading.Barrier(2, timeout=5)
        ids = iter(range(4))
        threads = set()

        def generate(endpoint, key, payload, run):
            i = next(ids)
            threads.add(threading.get_ident())
            barrier.wait()
            if i == 0:
                raise ValueError("provider unavailable")
            answer = "No code" if i == 1 else "```asm\n*=$0801\n.text $0d\n```"
            (run / "reconstructed_model_response.txt").write_text(answer)

        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(ev, "generate", generate),
            patch.dict(ev.os.environ, {"OPENROUTER_API_KEY": "mock-key"}),
            contextlib.redirect_stdout(io.StringIO()) as output,
        ):
            code = ev.main(
                [
                    "--openrouter",
                    "--model",
                    "test/model",
                    "--runs",
                    "4",
                    "--parallel",
                    "2",
                    "--output_dir",
                    tmp,
                ]
            )
            self.assertEqual(code, 2)
            self.assertEqual(len(threads), 2)
            root = Path(tmp)
            (summary,) = root.glob("batch_*.json")
            data = json.loads(summary.read_text())
            self.assertEqual(data["errors"], 1)
            self.assertEqual(data["failed"], 3)
            self.assertEqual(data["reasons"], {"generation": 1, "no_code": 1, "byte_mismatch": 2})
            self.assertEqual(len(set(data["runs"])), 4)
            self.assertEqual(len(list(leaderboard.collect(root))), 3)
            self.assertIn("0.0%–56.2%", output.getvalue())

    def test_summary_excludes_errors(self):
        error = dict(model="m", status="ERROR", reason="generation")
        data = batch.summarize({"a": error})
        self.assertIsNone(data["pass_rate"])
        self.assertIsNone(data["wilson_95"])
        data = batch.summarize(
            {
                "a": error,
                "b": dict(model="m", status="PASS", reason="identical"),
                "c": dict(model="m", status="FAIL", reason="no_code"),
            }
        )
        self.assertEqual(data["pass_rate"], 0.5)
        low, high = data["wilson_95"]
        self.assertAlmostEqual(low, 0.09453, places=4)
        self.assertAlmostEqual(high, 0.90547, places=4)

    def test_invalid_args(self):
        for args in [["--runs", "0"], ["--parallel", "-1"], ["--runs", "2", "--emulate"]]:
            with (
                self.subTest(args=args),
                contextlib.redirect_stderr(io.StringIO()),
                self.assertRaises(SystemExit),
            ):
                ev.main(args)
