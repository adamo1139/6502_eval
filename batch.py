"""Run repeated one-shot evaluations and report pass-rate uncertainty."""

import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from math import sqrt


def wilson_interval(passed, total):
    """Approximate 95% Wilson score interval for independent Bernoulli trials."""
    z = 1.96
    center = passed + z**2 / 2
    radius = z * sqrt(passed * (total - passed) / total + z**2 / 4)
    scale = total + z**2
    return max(0, (center - radius) / scale), min(1, (center + radius) / scale)


def summarize(results):
    counts = Counter(r["status"] for r in results.values())
    passed = counts["PASS"]
    scored = passed + counts["FAIL"]
    return {
        "model": next(iter(results.values()))["model"],
        "runs": sorted(results),
        "passed": passed,
        "failed": counts["FAIL"],
        "errors": counts["ERROR"],
        "pass_rate": passed / scored if scored else None,
        "wilson_95": wilson_interval(passed, scored) if scored else None,
        "reasons": Counter(r["reason"] for r in results.values()),
    }


def run_batch(args, runs, evaluate):
    workers = min(args.parallel, len(runs))
    print(f"Starting {len(runs)} attempts with up to {workers} in parallel", flush=True)
    results = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(evaluate, args, run): run for run in runs}
        try:
            for future in as_completed(futures):
                run = futures[future]
                result = future.result()
                results[run.name] = result
                print(
                    f"[{len(results)}/{len(runs)}] {run.name}  {result['status']} ({result['reason']})",
                    flush=True,
                )
        finally:
            # An interrupted batch must not start more paid requests.
            for future in futures:
                future.cancel()

    summary = summarize(results)
    path = runs[0].with_name("batch_" + runs[0].name[4:] + ".json")
    path.write_text(json.dumps(summary, indent=2) + "\n")
    passed, failed, errors = summary["passed"], summary["failed"], summary["errors"]
    print(f"{summary['model']}  {passed} passed, {failed} failed, {errors} errors")
    if summary["wilson_95"]:
        low, high = summary["wilson_95"]
        print(f"Pass rate: {summary['pass_rate']:.1%} (95% Wilson interval {low:.1%}–{high:.1%})")
    else:
        print("No scored attempts")
    print(f"Batch summary: {path}")
    return 2 if errors else int(bool(failed))
