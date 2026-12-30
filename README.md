# 6502 assembly evaluation

Can a model turn a technical article into a byte-exact Commodore 64 program?
This one-shot benchmark uses [A Mind Is Born](https://linusakesson.net/scene/a-mind-is-born/index.php)
by Linus Åkesson. The offline tests use J.B. Langston’s 64tass transcription in
`reference/a_mind_is_born.asm`. The article, demo and transcription belong to their respective authors.

## Leaderboard · v2

<!-- leaderboard:start -->
**8 models · 11 attempts**

| Rank | Model | Passes | Pass rate | Best matching bytes | Failures |
| ---: | :--- | ---: | ---: | ---: | :--- |
| 1 | `openai/gpt-6.2-astra` | 1/1 | 100.0% | 256/256 | — |
| 1 | `openai/gpt-6.3-astra` | 1/1 | 100.0% | 256/256 | — |
| 1 | `z-ai/glm-5.4` | 1/1 | 100.0% | 256/256 | — |
| 4 | `deepseek/deepseek-v4.1-flash-1214` | 0/3 | 0.0% | — | Assembly failed ×3 |
| 4 | `moonshotai/kimi-k3.1-pro` | 0/1 | 0.0% | 113/256 | Missing instruction coverage ×1 |
| 4 | `moonshotai/kimi-k3.2-flash` | 0/1 | 0.0% | 115/256 | Missing instruction coverage ×1 |
| 4 | `prime-intellect/intellect-4` | 0/1 | 0.0% | 10/256 | Missing instruction coverage ×1 |
| 4 | `z-ai/glm-5.3-flash` | 0/2 | 0.0% | — | No code block ×2 |
<!-- leaderboard:end -->

Models with the same pass rate share a rank and appear alphabetically.
Each attempt is a single response. A pass requires all 256 bytes and compliance
with the source rules. Best matching bytes shows the most positions matched
in any assembled output, including builds that violated a rule. A dash means
no build succeeded. With so few attempts, pass rates are preliminary.

[View individual results](results/v2.csv) · [Scoring rules](#scoring)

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

## Updating the leaderboard

Run `python leaderboard.py --import-runs eval_output` to merge new results by run
directory name. Review the CSV and README diff before publishing. The importer
checks the saved request against the default v2 prompt and verifies the reference
hash, assembler flags and strict scoring mode. It skips errors and legacy runs.
Only the run ID, model ID, verdict reason and matching byte count go into the CSV.

Run `python leaderboard.py` to rebuild the table from the committed CSV alone.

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

Each invocation submits the same system prompt and blog once, without repair or retries.
Only the first fenced block in the final answer is assembled with 64tass -C -a -B -i.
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
