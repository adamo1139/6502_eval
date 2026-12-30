# Leaderboard · v2

<!-- leaderboard:start -->
**17 models · 53 attempts**

| Rank | Model | Passes | Pass rate | 95% CI | Best matching bytes | Failures |
| ---: | :--- | ---: | ---: | ---: | ---: | :--- |
| 1 | `anthropic/claude-opus-5.6` | 1/1 | 100.0% | 20.7%–100.0% | 256/256 | — |
| 1 | `openai/gpt-6-astra` | 1/1 | 100.0% | 20.7%–100.0% | 256/256 | — |
| 1 | `openai/gpt-6.2-astra` | 1/1 | 100.0% | 20.7%–100.0% | 256/256 | — |
| 1 | `openai/gpt-6.3-astra` | 1/1 | 100.0% | 20.7%–100.0% | 256/256 | — |
| 5 | `z-ai/glm-5.4` | 1/6 | 16.7% | 3.0%–56.4% | 256/256 | Assembly failed ×2, No code block ×2, Missing instruction coverage ×1 |
| 6 | `amazon/ergo-1.0` | 0/2 | 0.0% | 0.0%–65.8% | — | Assembly failed ×2 |
| 6 | `anthropic/claude-opus-5.5` | 0/2 | 0.0% | 0.0%–65.8% | 256/256 | Byte mismatch ×1, Missing instruction coverage ×1 |
| 6 | `deepseek/deepseek-v4.1-flash-1214` | 0/13 | 0.0% | 0.0%–22.8% | 113/256 | Byte mismatch ×1, Assembly failed ×12 |
| 6 | `google/gemini-4-neon` | 0/1 | 0.0% | 0.0%–79.3% | 39/256 | Missing instruction coverage ×1 |
| 6 | `mistralai/mistral-5-flash` | 0/5 | 0.0% | 0.0%–43.4% | 115/256 | Assembly failed ×4, Missing instruction coverage ×1 |
| 6 | `moonshotai/kimi-k3.1-pro` | 0/1 | 0.0% | 0.0%–79.3% | 113/256 | Missing instruction coverage ×1 |
| 6 | `moonshotai/kimi-k3.2-flash` | 0/1 | 0.0% | 0.0%–79.3% | 115/256 | Missing instruction coverage ×1 |
| 6 | `nex-agi/nex-ic` | 0/5 | 0.0% | 0.0%–43.4% | — | Assembly failed ×5 |
| 6 | `prime-intellect/intellect-4` | 0/1 | 0.0% | 0.0%–79.3% | 10/256 | Missing instruction coverage ×1 |
| 6 | `tencent/hy4.1-flash` | 0/5 | 0.0% | 0.0%–43.4% | 189/256 | Assembly failed ×1, No code block ×2, Missing instruction coverage ×2 |
| 6 | `z-ai/glm-5.3` | 0/5 | 0.0% | 0.0%–43.4% | — | Assembly failed ×1, No code block ×4 |
| 6 | `z-ai/glm-5.3-flash` | 0/2 | 0.0% | 0.0%–65.8% | — | No code block ×2 |
<!-- leaderboard:end -->

The 95% confidence interval (CI) uses the Wilson method and assumes independent attempts with a stable pass probability.
Models with the same pass rate share a rank and appear alphabetically.
Each attempt is a single response. A pass requires all 256 bytes and compliance
with the source rules. Best matching bytes shows the most positions matched
in any assembled output, including builds that violated a rule. A dash means
no build succeeded. With so few attempts, pass rates are preliminary.

[View individual results](results/v2.csv) · [Scoring rules](README.md#scoring)

## Updating the leaderboard

Run `python leaderboard.py --import-runs eval_output` to merge new results by run
directory name. By default this commits any pending changes in `LEADERBOARD.md`
and `results/v2.csv`, including earlier edits to those two files. Other staged
files stay staged. An unchanged leaderboard creates no commit. Use `--no-commit`
to review edits first. Run `git push origin main` to publish the commits.

The importer
checks the saved request against the default v2 prompt and verifies the reference
hash, assembler flags and strict scoring mode. It skips errors and legacy runs.
Only the run ID, model ID, verdict reason and matching byte count go into the CSV.

Run `python leaderboard.py` to rebuild the table from the committed CSV alone.
