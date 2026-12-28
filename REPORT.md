# spicebench: simulator-graded circuit design with small language models

## Question
How often can a small local model design a circuit that meets a measurable specification, and does
telling it what the simulator measured help it more than simply asking again?

## Method
- **Tasks.** 100 test, 30 dev and 400 confirm tasks in ten families, drawn from disjoint parameter grids
  ([dataset card](DATASET.md)).
- **Grading.** The netlist is parsed, checked against the family's design rules, simulated with an
  ngspice AC sweep and measured. Any circuit that meets the specification passes.
- **Conditions.** Up to three tries. Both conditions share the first answer. After a failure,
  `feedback` gets the grader's message (for example the measured cutoff) and `blind_retry` gets only
  "That is not correct".
- **Models.** 4-bit MLX conversions from `mlx-community` at pinned revisions (see `configs/`), served
  by `mlx_lm.server`, temperature 0, thinking mode off, 2000 tokens per answer (4000 in the
  preregistered run). The server handles seeded requests one at a time.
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

## Preregistered feedback experiment
The plan, its amendments and the power calculation are in [PREREGISTRATION.md](PREREGISTRATION.md).
Qwen3.5-9B, prompt `reasoning-v5` unchanged, 4000 tokens per answer, confirm split.

| Tasks | n | Only feedback / only blind | Feedback − blind, points (95%) | McNemar p |
|---|---|---|---|---|
| **all tasks (primary)** | 100 | 4 / 3 | +1.0 (−4.8 to +6.7) | 1 |
| first answer complete but wrong | 9 | 1 / 1 | +0.0 (−35.6 to +35.6) | 1 |
| first answer cut off | 46 | 3 / 2 | +2.2 (−8.7 to +12.9) | 1 |

First try 45/100 (36–55%), with feedback 61/100 (51–70%), blind 60/100 (50–69%). All 100 requests are
distinct. **H0 is not rejected.**

Departures from the plan:
- **100 of the planned 200 tasks.** Five blocks of 20 finished before the 12:00 limit; they are the
  first 100 tasks of the split. At that size the exact test has 54% power for the planned difference
  (80% needs 170). The primary interval lies below 10 points, but a difference of a few points in
  either direction remains possible.
- **The second model (Qwen3.5-2B) was not run.** It was conditional on time remaining.
- The two amendments made before any outcome was saved (serial requests, later clock limit).

What the run does and does not show:
- **Doubling the token budget did not remove truncation.** 46 of 55 failed first answers were cut off,
  against 59 of 71 on test at 2000 tokens (different tasks).
- Retrying solved 16 of the 55 tasks with feedback and 15 blind.
- Only 9 failed first answers were complete circuits, the case where the measurement says something
  new. Nothing can be concluded about them.
- The forgiving parser would give 62 and 61.

| Family | First try | Feedback | Blind |
|---|---|---|---|
| divider | 10/10 | 10/10 | 10/10 |
| lowpass | 7/10 | 9/10 | 9/10 |
| highpass | 5/10 | 8/10 | 9/10 |
| inverting | 5/10 | 9/10 | 9/10 |
| noninverting | 8/10 | 10/10 | 9/10 |
| bandpass | 0/10 | 0/10 | 0/10 |
| loaded divider | 3/10 | 7/10 | 6/10 |
| active lowpass | 7/10 | 8/10 | 8/10 |
| butterworth | 0/10 | 0/10 | 0/10 |
| notch | 0/10 | 0/10 | 0/10 |

Under component tolerance the 61 designs passing with feedback averaged 97.4% yield against 100% for
the references on the same tasks; 57 of 61 stayed at 95% or better.

## Threats to validity
- One capable model, one quantisation, one run per condition and split.
- Reruns are not guaranteed to be bit-identical (prompt caching in the server), so single tasks may flip between runs.
- Dev is small (30 tasks, three revisions compared), and its score overstated test by a wide margin.
- Tasks are textbook circuits, so a pass shows recall and arithmetic more than design ability.
- Targets come from short grids: only 66 of the 100 test requests are distinct.

## Next steps
See [RESEARCH.md](RESEARCH.md). Testing feedback properly needs more answers that are complete but
wrong, so the first job is to stop the model running out of tokens, tuned on the dev split. Confirm
tasks 101–400 have not been shown to any model; a further test on them needs its own preregistration,
not an extension of this one.

## Reproduce
```bash
make verify    # every table above, from the saved answers, no model needed
make figures   # the two figures
make reproduce CONFIG=configs/qwen3.5-9b-4bit.json
```
