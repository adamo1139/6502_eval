"""Update the public v2 results and leaderboard from local evaluation runs."""

import argparse
import csv
import hashlib
import importlib
import json
import re
import subprocess
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path

from batch import wilson_interval

ev = importlib.import_module("6502eval")
CSV = ev.ROOT / "results/v2.csv"
LEADERBOARD = ev.ROOT / "LEADERBOARD.md"
START = "<!-- leaderboard:start -->"
END = "<!-- leaderboard:end -->"
FIELDS = ["run", "model", "reason", "matching_bytes"]
FAILURES = {
    "no_code": "No code block",
    "compilation_failed": "Assembly failed",
    "non_instruction_code": "Missing instruction coverage",
    "forbidden_byte_directive": "Forbidden directive",
    "byte_mismatch": "Byte mismatch",
}


def collect(directory):
    reference = hashlib.sha256(ev.REFERENCE.read_bytes()).hexdigest()
    args = argparse.Namespace(blog=ev.INPUTS / "blog.txt", prompts=ev.INPUTS / "prompts.toml")
    for path in sorted(directory.glob("run_*/result.json")):
        result = json.loads(path.read_text())
        model = result.get("model")
        reason = result.get("reason")
        if not (
            model
            and result.get("strict_source") is True
            and result.get("reference_sha256") == reference
            and result.get("flags") == ev.FLAGS
            and (reason == "identical" or reason in FAILURES)
            and result.get("status") == ("PASS" if reason == "identical" else "FAIL")
        ):
            continue
        request = path.with_name("request.json")
        if not request.exists() or json.loads(request.read_text()) != ev.build_request(args, model):
            continue
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._:/-]*", model):
            raise ValueError(f"Check model ID in {path}")
        yield dict(
            run=path.parent.name,
            model=model,
            reason=reason,
            matching_bytes=str(result.get("matching_bytes", "")),
        )


def render(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[row["model"]].append(row)
    lines = [
        f"**{len(groups)} models · {len(rows)} attempts**",
        "",
        "| Rank | Model | Passes | Pass rate | 95% CI | Best matching bytes | Failures |",
        "| ---: | :--- | ---: | ---: | ---: | ---: | :--- |",
    ]
    scores = []
    for model, runs in groups.items():
        counts = Counter(run["reason"] for run in runs)
        passed = counts.pop("identical", 0)
        best = max((int(r["matching_bytes"]) for r in runs if r["matching_bytes"]), default=None)
        failures = ", ".join(f"{FAILURES[k]} ×{n}" for k, n in sorted(counts.items()))
        rate = Fraction(passed, len(runs))
        low, high = wilson_interval(passed, len(runs))
        score = "—" if best is None else f"{best}/256"
        scores.append(
            (
                -rate,
                model,
                f"`{model}` | {passed}/{len(runs)} | {float(rate):.1%} | {low:.1%}–{high:.1%} | {score} | {failures or '—'} |",
            )
        )
    previous = None
    for position, (negative_rate, _, line) in enumerate(sorted(scores), 1):
        if negative_rate != previous:
            rank = position
            previous = negative_rate
        lines.append(f"| {rank} | {line}")
    return "\n".join(lines)


def commit_results():
    paths = [str(path.relative_to(ev.ROOT)) for path in (LEADERBOARD, CSV)]
    diff = subprocess.run(["git", "diff", "--quiet", "HEAD", "--", *paths], cwd=ev.ROOT)
    if diff.returncode == 0:
        print("Leaderboard unchanged. No commit needed.")
        return
    if diff.returncode != 1:
        diff.check_returncode()
    # Both files are tracked. Leave any unrelated staged work in the index.
    subprocess.run(
        ["git", "commit", "--only", "-m", "Update v2 leaderboard results", "--", *paths],
        cwd=ev.ROOT,
        check=True,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--import-runs",
        type=Path,
        metavar="DIR",
        help="Merge local scored runs and commit leaderboard changes",
    )
    parser.add_argument(
        "--no-commit", action="store_true", help="Leave imported changes uncommitted"
    )
    args = parser.parse_args()
    rows = {}
    if CSV.exists():
        with CSV.open(newline="") as source:
            rows = {r["run"]: r for r in csv.DictReader(source)}
    if args.import_runs:
        if not args.import_runs.is_dir():
            parser.error("Run directory does not exist")
        for row in collect(args.import_runs):
            if rows.setdefault(row["run"], row) != row:
                parser.error(f"Conflicting results for {row['run']}")
        with CSV.open("w", newline="") as output:
            writer = csv.DictWriter(output, fieldnames=FIELDS, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows[k] for k in sorted(rows))
    table = render(rows.values())
    before, rest = LEADERBOARD.read_text(encoding="utf-8").split(START)
    _, after = rest.split(END)
    LEADERBOARD.write_text(f"{before}{START}\n{table}\n{END}{after}", encoding="utf-8")
    print(table, flush=True)
    if args.import_runs and not args.no_commit:
        try:
            commit_results()
        except (OSError, subprocess.CalledProcessError) as exc:
            parser.error(f"Results saved locally but Git could not commit them: {exc}")


if __name__ == "__main__":
    main()
