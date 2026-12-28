# spicebench: simulator-graded circuit design with small language models

## Question
How often can a small local model design a circuit that meets a measurable specification, and does
telling it what the simulator measured help it more than simply asking again?

## Method
- **Tasks.** 100 test and 30 dev tasks in ten families, drawn from disjoint parameter grids
  ([dataset card](DATASET.md)).
- **Grading.** The netlist is parsed, checked against the family's design rules, simulated with an
  ngspice AC sweep and measured. Any circuit that meets the specification passes.
- **Conditions.** Up to three tries. Both conditions share the first answer. After a failure,
  `feedback` gets the grader's message (for example the measured cutoff) and `blind_retry` gets only
  "That is not correct".
- **Models.** 4-bit MLX conversions from `mlx-community` at pinned revisions (see `configs/`), served
  by `mlx_lm.server`, temperature 0, thinking mode off, 2000 tokens per answer, 4 requests at a time.
- **Statistics.** 95% Wilson intervals; exact two-sided McNemar test on the paired final verdicts.
- **Software** is recorded in every result file (ngspice 47, mlx-lm 0.32.2 for the test runs).

## Prompt history
All prompts are in `spicebench/prompts.py`; all answers are in `results/`.

| Prompt | Change | Model and split | First try | With feedback | Blind |
|---|---|---|---|---|---|
| v1 (not saved) | an earlier variant of v2; text and settings not recorded | 0.6B, 2B; first 60 test | 0/60 | 0/60 | 0/60 |
| `code-only-v2` | code only, with a format example, 300 tokens | 0.6B, 2B, 9B; first 60 test | 0/60 | 0/60 | 0/60 |
| `reasoning-v3` | reason first, no example, 1500 tokens | 9B; dev | 9/30 | 16/30 | 11/30 |
| `reasoning-v4` | "under 250 words", 1500 tokens | 9B; dev | 1/30 | 14/30 | 12/30 |
| `reasoning-v5` | v3, plus no rounding and no unneeded op-amp, 2000 tokens | 9B; dev | 14/30 | 20/30 | 19/30 |

![Dev split, prompt revisions](figures/dev.svg)

- v2 failures showed answers copying the format example and no reasoning. That diagnosis came from
  reading answers to test tasks; the fix (no example, room to reason) is general, and every later
  revision was chosen on the dev split.
- **v4 was worse.** Asked to be brief, the model added op-amps to passive filters and used numbers in
  place of the node names `in` and `out`.
- **v5 changed two things at once**, wording and token limit, so its gain cannot be assigned to either.
- **Grader fix during tuning.** The parser rejected node names such as `v+` and `v-`, which hid correct
  designs. It now accepts them and renames internal nodes. The stored v3 answers were re-graded (first
  try 5 → 9, noted in the file). The older runs still score 0.
- v5 was committed before its test run, and the test split was run once per model.

## Test results

![Test split](figures/test.svg)

| Model | First try | 3 tries, feedback | 3 tries, blind | Only feedback / only blind | McNemar p |
|---|---|---|---|---|---|
| Qwen3.5-9B | 29/100 (21–39%) | 55/100 (45–64%) | 53/100 (43–62%) | 11 / 9 | 0.82 |
| Qwen3.5-0.8B | 0/100 (0–4%) | 0/100 (0–4%) | 0/100 (0–4%) | 0 / 0 | 1 |
| Qwen3-0.6B | 0/100 (0–4%) | 0/100 (0–4%) | 0/100 (0–4%) | 0 / 0 | 1 |

Counting each of the 66 distinct requests once, the 9B model scores 18/66, 35/66 and 36/66.

### By family, Qwen3.5-9B
| Tier | Family | First try | Feedback | Blind |
|---|---|---|---|---|
| 1 | divider | 10/10 | 10/10 | 10/10 |
| 1 | lowpass | 4/10 | 10/10 | 10/10 |
| 1 | highpass | 2/10 | 8/10 | 5/10 |
| 1 | inverting | 6/10 | 8/10 | 8/10 |
| 1 | noninverting | 4/10 | 9/10 | 5/10 |
| 1 | bandpass | 0/10 | 1/10 | 0/10 |
| 2 | loaded divider | 3/10 | 6/10 | 9/10 |
| 2 | active lowpass | 0/10 | 3/10 | 5/10 |
| 3 | butterworth | 0/10 | 0/10 | 0/10 |
| 3 | notch | 0/10 | 0/10 | 1/10 |

Family differences between the two conditions go both ways, and ten tasks per family is too few to
read them.

### Why first answers failed
| Model | Failed | Ran out of tokens | Unreadable netlist | Broke a design rule | No output | Missed the spec |
|---|---|---|---|---|---|---|
| Qwen3.5-9B | 71 | 59 | 5 | 2 | 1 | 4 |
| Qwen3.5-0.8B | 100 | 54 | 42 | 2 | 2 | 0 |
| Qwen3-0.6B | 100 | 70 | 29 | 0 | 1 | 0 |

The small models mostly do not produce the netlist format at all, or repeat themselves until the
limit. Their zeros say little about how much circuit theory they hold.

### Retries, split by why the first answer failed (exploratory)
| Qwen3.5-9B first answer | Solved later, feedback | Solved later, blind |
|---|---|---|
| ran out of tokens | 21/59 | 20/59 |
| complete but wrong | 5/12 | 4/12 |

This split was chosen after seeing the results. It suggests why feedback adds little here: a truncated
answer has nothing to measure, so the message is nearly empty, and that is most failures. Only 12
tasks could have shown a feedback effect, too few to test one.

### Parser strictness (sensitivity)
Forgiving two format slips (`R R1 in out 1k`, and a space before the suffix) would change the 9B
scores from 29 to 32 on the first try, and from 55 and 53 to at least 57 and 57 after retries. The
parser was not loosened after seeing test results.

### Component tolerance
Every one of the 55 designs passing with feedback kept meeting its specification in all 100 Monte
Carlo copies (resistors ±1%, capacitors and inductors ±5%), as did the reference designs for the same
tasks (`results/*.yield.json`). At these tolerances and pass bands, yield does not discriminate.

## Threats to validity
- One capable model, one quantisation, one run per condition.
- Reruns are not guaranteed to be bit-identical (prompt caching in the server), so single tasks may flip between runs.
- Dev is small (30 tasks, three revisions compared), and its score overstated test by a wide margin.
- Tasks are textbook circuits, so a pass shows recall and arithmetic more than design ability.
- Targets come from short grids: only 66 of the 100 test requests are distinct.

## Next steps
See [RESEARCH.md](RESEARCH.md). The most informative next run is a larger token limit, which would
remove most truncation and leave enough complete wrong answers to test the value of feedback.

## Reproduce
```bash
make verify    # every table above, from the saved answers, no model needed
make figures   # the two figures
make reproduce CONFIG=configs/qwen3.5-9b-4bit.json
```
