import argparse
import csv
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import leaderboard as board


class LeaderboardTests(unittest.TestCase):
    def test_ties_and_partial_builds(self):
        rows = [
            dict(model="a", reason="identical", matching_bytes="256"),
            dict(model="a", reason="no_code", matching_bytes=""),
            dict(model="b", reason="non_instruction_code", matching_bytes="256"),
            dict(model="c", reason="compilation_failed", matching_bytes=""),
        ]
        table = board.render(rows)
        self.assertIn("| 1 | `a` | 1/2 | 50.0%", table)
        self.assertIn("| 2 | `b` | 0/1 | 0.0% | 0.0%–79.3% | 256/256", table)
        self.assertIn("| 2 | `c` | 0/1 | 0.0% | 0.0%–79.3% | —", table)

    def test_only_comparable_runs(self):
        ev = board.ev
        args = argparse.Namespace(blog=ev.INPUTS / "blog.txt", prompts=ev.INPUTS / "prompts.toml")
        request = ev.build_request(args, "test/model")
        result = dict(
            model="test/model",
            strict_source=True,
            flags=ev.FLAGS,
            reference_sha256=hashlib.sha256(ev.REFERENCE.read_bytes()).hexdigest(),
            status="FAIL",
            reason="no_code",
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for i, overrides in enumerate(
                [
                    {},
                    {"strict_source": False},
                    {"status": "ERROR"},
                    {"flags": []},
                    {"reference_sha256": "other"},
                    {},
                ]
            ):
                run = root / f"run_{i}"
                run.mkdir()
                (run / "result.json").write_text(json.dumps(result | overrides))
                (run / "request.json").write_text(json.dumps(request if i != 5 else {}))
            self.assertEqual([r["run"] for r in board.collect(root)], ["run_0"])

    def test_published_table(self):
        with board.CSV.open(newline="") as source:
            rows = list(csv.DictReader(source))
        self.assertEqual(len(rows), len({r["run"] for r in rows}))
        self.assertIn(board.render(rows), board.LEADERBOARD.read_text(encoding="utf-8"))
