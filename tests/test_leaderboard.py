import argparse
import csv
import hashlib
import json
import subprocess
import sys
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

    def test_import_commits_only_results_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            def git(*args):
                return subprocess.check_output(["git", *args], cwd=root, text=True).strip()

            git("init", "-q")
            git("config", "user.name", "Test")
            git("config", "user.email", "test@example.com")
            git("config", "commit.gpgsign", "false")
            for name in (
                "leaderboard.py",
                "6502eval.py",
                "batch.py",
                "LEADERBOARD.md",
                "results/v2.csv",
                "reference/a_mind_is_born.prg",
            ):
                path = root / name
                path.parent.mkdir(exist_ok=True)
                path.write_bytes((board.ev.ROOT / name).read_bytes())
            git("add", ".")
            git("commit", "-qm", "Initial")
            (root / "other").touch()
            git("add", "other")
            with (root / "results/v2.csv").open("a") as out:
                out.write("run_test,test/model,no_code,\n")
            (root / "runs").mkdir()
            cmd = [sys.executable, "leaderboard.py", "--import-runs", "runs"]
            subprocess.check_output([*cmd, "--no-commit"], cwd=root)
            self.assertEqual(git("rev-list", "--count", "HEAD"), "1")
            subprocess.check_output(cmd, cwd=root)
            subprocess.check_output(cmd, cwd=root)
            self.assertEqual(git("rev-list", "--count", "HEAD"), "2")
            self.assertEqual(git("diff", "--cached", "--name-only"), "other")
            self.assertEqual(
                git("diff", "--name-only", "HEAD~", "HEAD").splitlines(),
                ["LEADERBOARD.md", "results/v2.csv"],
            )

    def test_published_table(self):
        with board.CSV.open(newline="") as source:
            rows = list(csv.DictReader(source))
        self.assertEqual(len(rows), len({r["run"] for r in rows}))
        self.assertIn(board.render(rows), board.LEADERBOARD.read_text(encoding="utf-8"))
