"""One-shot 6502 evaluation. Exit codes: 0 exact match, 1 model failure, 2 run error."""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path

import requests
import toml
from dotenv import dotenv_values

from batch import run_batch

ROOT = Path(__file__).resolve().parent
INPUTS = ROOT / "inputs"
REFERENCE = ROOT / "reference" / "a_mind_is_born.prg"
OPENROUTER = "https://openrouter.ai/api/v1/chat/completions"
FLAGS = ["-C", "-a", "-B", "-i"]
PRG = "generated_model_output.prg"
EXIT = {"PASS": 0, "FAIL": 1, "ERROR": 2}


def credentials(args):
    config = {}
    if not args.openrouter:
        config = json.loads(Path(args.api_config).read_text(encoding="utf-8"))
        if not isinstance(config, dict):
            raise ValueError("API config must be a JSON object")
    endpoint = OPENROUTER if args.openrouter else config.get("api_endpoint")
    model = args.model or config.get("model_name")
    key = config.get("api_key")
    if endpoint == OPENROUTER:
        env = dotenv_values(ROOT / ".env")
        key = os.getenv("OPENROUTER_API_KEY", "").strip() or env.get("OPENROUTER_API_KEY") or key
    if not all(isinstance(value, str) and value.strip() for value in (endpoint, model, key)):
        raise ValueError(
            "Missing endpoint, model or API key. For OpenRouter set OPENROUTER_API_KEY."
        )
    return endpoint, model, key


def strict_source(args):
    return Path(args.blog).name != "blog_v1.txt"


def build_request(args, model):
    prompts = toml.load(args.prompts)
    blog = Path(args.blog).read_text(encoding="utf-8")
    system, before, after = (
        prompts[k] for k in ("system_prompt", "user_preprompt", "user_afterprompt")
    )
    if not all((system, before, after, blog)):
        raise ValueError("Empty prompt or blog")
    if strict_source(args):
        rules = prompts.get("source_rules") or toml.load(INPUTS / "prompts.toml")["source_rules"]
        system += "\n" + rules
    user = f"{before}\n\n--- BLOG CONTENT START ---\n{blog}\n--- BLOG CONTENT END ---\n\n{after}"
    return {
        "model": model,
        "stream": True,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    }


def generate(endpoint, key, payload, run):
    headers = {"Authorization": f"Bearer {key}"}
    with requests.post(
        endpoint, headers=headers, json=payload, stream=True, timeout=1800, allow_redirects=False
    ) as response:
        if response.status_code != 200:
            raise ValueError(
                f"HTTP {response.status_code} {response.text.replace(key, '[redacted]')[:500]}"
            )
        with (
            (run / "raw_api_stream.jsonl").open("w") as raw,
            (run / "reconstructed_model_response.txt").open("w", encoding="utf-8") as answer,
        ):
            finished = False
            for line in response.iter_lines():
                if not line or line.startswith(b":"):
                    continue
                data = line.decode().removeprefix("data:").strip()
                if data == "[DONE]":
                    finished = True
                    break
                event = json.loads(data)
                raw.write(data + "\n")
                if event.get("error"):
                    raise ValueError(f"API error: {event['error']}")
                if not event.get("choices"):
                    continue
                choice = event["choices"][0]
                if choice.get("error") or choice.get("finish_reason") == "error":
                    raise ValueError("Provider failed during generation")
                finished |= bool(choice.get("finish_reason"))
                # Reasoning may contain draft programs. Only evaluate the final answer.
                chunk = (choice.get("delta") or {}).get("content")
                if chunk:
                    answer.write(chunk)
            if not finished:
                raise ValueError("Incomplete API stream")


def source_violation(code, listing, actual):
    # Ignore comments and quoted literals, including escaped quotes in 64tass.
    tokens = re.sub(r""""(?:""|[^"\n])*"|'(?:''|[^'\n])*'|;[^\n]*""", " ", code)
    if re.search(r"\.byte?\b", tokens, re.I):
        return "forbidden_byte_directive"

    # In a 64tass -s listing, '.' denotes instructions and '>' denotes data.
    # The physical address precedes an optional logical PC after .logical.
    start = int.from_bytes(actual[:2], "little")
    instructions = {}
    for line in listing.splitlines():
        match = re.match(r"^\.([\da-f]+)\t(?:[\da-f]{4,8}\t)?([\da-f ]+)\t", line, re.I)
        if match:
            offset = int(match[1], 16) - start + 2
            instructions.update(enumerate(bytes.fromhex(match[2]), offset))
    if any(instructions.get(i) != actual[i] for i in range(0x32, min(0xF4, len(actual)))):
        return "non_instruction_code"
    return None


def score(run, compiler, reference, result):
    answer = (run / "reconstructed_model_response.txt").read_text(encoding="utf-8")
    # Only a standalone fence closes the block. Comments may contain backticks.
    block = re.search(r"^[ \t]*```[^`\n]*\n(.*?)^[ \t]*```[ \t]*$", answer, re.M | re.S)
    code = block[1].strip() if block else ""
    if not code:
        return "FAIL", "no_code"
    source = run / "parsed_model_output.asm"
    source.write_text(code, encoding="utf-8")
    prg = run / PRG
    with (run / "compilation.log").open("wb") as log:
        proc = subprocess.run(
            [compiler, *FLAGS, "-L", "assembly.lst", "-s", source.name, "-o", PRG],
            cwd=run,
            stdout=log,
            stderr=subprocess.STDOUT,
            timeout=60,
        )
    if proc.returncode < 0:
        raise RuntimeError(f"Assembler terminated by signal {-proc.returncode}")
    if proc.returncode:
        return "FAIL", "compilation_failed"
    actual = prg.read_bytes()
    matches = sum(a == b for a, b in zip(actual, reference))
    result.update(
        compiled=True,
        prg=PRG,
        size=len(actual),
        matching_bytes=matches,
        differing_bytes=max(len(actual), len(reference)) - matches,
        sha256=hashlib.sha256(actual).hexdigest(),
    )
    message = f"{len(actual)} bytes, {result['differing_bytes']} differing positions"
    violation = None
    if result["strict_source"]:
        violation = source_violation(code, (run / "assembly.lst").read_text(), actual)
        if violation:
            message += f", {violation}"
    (run / "validation.log").write_text(message + "\n")
    if violation:
        return "FAIL", violation
    return ("PASS", "identical") if actual == reference else ("FAIL", "byte_mismatch")


def emulate(prg):
    command = ["x64sc"] if shutil.which("x64sc") else ["flatpak", "run", "net.sf.VICE"]
    try:
        # A plain RUN avoids the early return to BASIC observed with RUN: on VICE 3.8.
        subprocess.run(
            [
                *command,
                "-model",
                "c64c",
                "-sidenginemodel",
                "257",
                "+autostartwithcolon",
                "-autostart",
                str(prg.resolve()),
            ],
            check=True,
        )
    except (OSError, subprocess.CalledProcessError) as exc:
        print(f"VICE launch failed. Score unchanged. {exc}")


def evaluate(args, run):
    result = {
        "model": args.model,
        "compiled": False,
        "flags": FLAGS,
        "strict_source": strict_source(args),
    }
    key = None
    stage = "setup"
    try:
        endpoint, model, key = credentials(args)
        result["model"] = model
        compiler = shutil.which(args.tass_path)
        if not compiler:
            raise ValueError(f"Assembler not found: {args.tass_path}")
        reference = Path(args.reference_prg).read_bytes()
        if not reference:
            raise ValueError("Empty reference PRG")
        result.update(
            reference_size=len(reference), reference_sha256=hashlib.sha256(reference).hexdigest()
        )
        payload = build_request(args, model)
        (run / "request.json").write_text(json.dumps(payload, indent=2))
        stage = "generation"
        if args.runs == 1:
            print(f"Evaluating {model}...", flush=True)
        generate(endpoint, key, payload, run)
        stage = "scoring"
        status, reason = score(run, str(Path(compiler).absolute()), reference, result)
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.TimeoutExpired) as exc:
        status, reason = "ERROR", stage
        result["error"] = str(exc).replace(key, "[redacted]") if key else str(exc)
    result.update(status=status, reason=reason)
    (run / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    summary = f"{result['model']}  {status} ({reason})  {run}"
    (run / "evaluation.log").write_text(summary + "\n" + result.get("error", ""))
    if args.runs == 1:
        if "error" in result:
            print(result["error"])
        elif result["compiled"]:
            print((run / "validation.log").read_text().strip())
        print(summary, flush=True)
    if args.emulate and result["compiled"]:
        emulate(run / PRG)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--blog", default=INPUTS / "blog.txt")
    parser.add_argument("--prompts", default=INPUTS / "prompts.toml")
    parser.add_argument("--reference_prg", default=REFERENCE)
    parser.add_argument("--output_dir", default="eval_output")
    parser.add_argument("--tass_path", default="64tass")
    provider = parser.add_mutually_exclusive_group()
    provider.add_argument("--api-config", default=ROOT / "config" / "api_config.json")
    provider.add_argument(
        "--openrouter", action="store_true", help="Use OpenRouter and OPENROUTER_API_KEY"
    )
    parser.add_argument("--model", help="Model ID, overrides the config default")
    parser.add_argument(
        "--emulate",
        action="store_true",
        help="Launch VICE after successful assembly, even on mismatch",
    )
    parser.add_argument("--runs", type=int, default=1, help="Total attempts (default 1)")
    parser.add_argument(
        "--parallel", type=int, default=4, help="Maximum concurrent attempts (default 4)"
    )
    args = parser.parse_args(argv)
    if args.runs < 1 or args.parallel < 1:
        parser.error("--runs and --parallel must be positive")
    if args.runs > 1 and args.emulate:
        parser.error("--emulate is available for single runs only")
    if args.openrouter and not args.model:
        parser.error("--openrouter requires --model")
    try:
        Path(args.output_dir).mkdir(parents=True, exist_ok=True)
        prefix = datetime.now().strftime("run_%Y%m%d_%H%M%S_")
        runs = [
            Path(tempfile.mkdtemp(prefix=prefix, dir=args.output_dir)) for _ in range(args.runs)
        ]
        if args.runs > 1:
            return run_batch(args, runs, evaluate)
        return EXIT[evaluate(args, runs[0])["status"]]
    except OSError as exc:
        parser.error(f"Evaluation I/O error: {exc}")


if __name__ == "__main__":
    raise SystemExit(main())
