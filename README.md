# 6502 assembly evaluation

Can a model turn a technical article into a byte-exact Commodore 64 program?
This one-shot benchmark uses [A Mind Is Born](https://linusakesson.net/scene/a-mind-is-born/index.php)
by Linus Åkesson. The offline tests use J.B. Langston’s 64tass transcription in
`reference/a_mind_is_born.asm`. The article, demo and transcription belong to their respective authors.

[View the v2 leaderboard](LEADERBOARD.md)

## Quick start

Install Python 3.9+ and put `64tass` on your PATH. From the repository root, run

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest -v
```

The tests use the real assembler and simulate the API and emulator.
For a live run, set `OPENROUTER_API_KEY` in the shell or in `.env` and replace
`provider/model-id` with your chosen model. The shell takes precedence.
Live requests may incur provider charges.

```sh
python 6502eval.py --openrouter --model provider/model-id
```

For another OpenAI-compatible streaming endpoint, copy `config/api_config.example.json`
to `config/api_config.json`, fill in the values and run `python 6502eval.py`.
Use `--api-config FILE` for another config path. Keep keys and run logs private.
Assemble untrusted model output in an isolated environment without sensitive files.

## Repeated attempts

To run ten one-shot requests for one model, with up to three in flight at once, use

```sh
python 6502eval.py --openrouter --model google/gemini-4-neon --runs 10 --parallel 3
```

Each request may incur a separate charge. The defaults are one attempt and
a concurrency limit of four. Use `--parallel 1` for sequential attempts.
Playback with `--emulate` is available for single attempts only.

Each attempt gets its own run directory. The batch also writes
`eval_output/batch_*.json` with run IDs, outcome counts, reasons, pass rate
and a 95% Wilson confidence interval. The estimate assumes independent attempts
with a stable pass probability. Provider caching can reduce independence.
Errors are excluded from the denominator. If every attempt errors, the rate
and interval are unavailable. A batch exits with 2 for any error, 1 for any
failure without errors, and 0 if all attempts pass.

Run `python leaderboard.py --import-runs eval_output` to include eligible
attempts in the leaderboard and commit both results files locally. Add
`--no-commit` to review changes first. Each run counts once across batches.

## Repository layout

| Directory | Contents |
| --- | --- |
| `inputs/` | Prompt templates and both versions of the article |
| `reference/` | Original PRG and annotated 64tass assembly |
| `config/` | Example configuration and your ignored local configuration |
| `results/` | Public leaderboard data |
| `tests/` | Offline pipeline tests |
| `eval_output/` | Local results created under the current working directory |

## Scoring

The default input (v2, `inputs/blog.txt`) includes the complete 256-byte hex dump from
`reference/a_mind_is_born.prg`. The dump takes precedence over the prose, including the BASIC
line pointer. The source must avoid `.byte` and `.byt` everywhere. The evaluator checks
the 64tass listing (`assembly.lst`) for instructions covering all 194 bytes at
file offsets `$32` through `$F3`. Other data directives are allowed for the header,
SID settings, script and pitch tables. A verbatim data dump fails even if the PRG matches.
Use `--blog inputs/blog_v1.txt` for the historical prompt and byte-only scoring without the dump.

Each attempt submits the same system prompt and blog once, without repair or retries.
The CLI prints progress and the verdict. The streamed response stays in the run directory.
The evaluator assembles the first triple-backtick block with `64tass -C -a -B -i`.
Put fences on their own lines. Surrounding prose is ignored. Assembly comments
beginning with `;` are preserved and excluded from the directive check.
The entire PRG including the load address must match `reference/a_mind_is_born.prg`.

| Exit | Result | Meaning |
| --- | --- | --- |
| 0 | PASS | Byte-identical and compliant with the selected source rules |
| 1 | FAIL | No code, assembly failed, source rule violation, or bytes differ |
| 2 | ERROR | Setup, transport, or evaluation error. No score |

Each run gets its own directory in eval_output. Read result.json for the verdict and
request.json for the submitted payload. The stream, final answer, source, build log
and generated_model_output.prg are saved as each stage completes.

## VICE playback

`--emulate` launches VICE after scoring any successful build, including a byte mismatch.
It uses x64sc on PATH or the net.sf.VICE Flatpak. Playback does not affect the verdict.
To play the original with the same settings, run

```sh
flatpak run net.sf.VICE -model c64c -sidenginemodel 257 +autostartwithcolon \
  -autostart "$PWD/reference/a_mind_is_born.prg"
```

This selects a PAL C64C with reSID 8580. The plus sign in `+autostartwithcolon`
disables the trailing colon, so VICE types `RUN`. With VICE 3.8 the original returned
to BASIC after about two seconds with the default autostart settings. Using plain
`RUN` resolved the early exit in the local test. The suspected interaction between
the BASIC input buffer and the interrupt handler remains unconfirmed.
