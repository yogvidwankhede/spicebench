# Research guide

How to extend spicebench, and questions it can answer next. What has been run so far is in
[REPORT.md](REPORT.md); nothing under Open questions has been run.

## Start here
The 9B model fails mostly by running out of tokens (59 of 71 first answers at 2000 tokens, 46 of 55 at
4000), which leaves the feedback condition with little to say. On the dev split, find a prompt or
budget under which most answers finish, then preregister a new comparison on confirm tasks 101 onward.

## The loop
    config (configs/*.json)  ->  python -m spicebench.run  ->  results/<name>.json (every answer, verbatim)
                                                           ->  python -m spicebench.report  ->  tables

Result files hold the config, the prompt text, library versions and every model answer with its
grader verdict, so any analysis can be redone without the model. `make verify` re-grades all of them.
A stopped run resumes from its output file when the config matches.

## Config keys
| Key | Default | Meaning |
|---|---|---|
| `name` | required | label, and the result file name |
| `model`, `revision` | – | Hugging Face repo and commit, used by `scripts/reproduce.sh` |
| `split` | `test` | `dev` for anything you iterate on |
| `prompt` | `reasoning-v5` | a key of `PROMPTS` in `spicebench/prompts.py` |
| `modes` | feedback, blind_retry | keys of `STRATEGIES` |
| `attempts` | 3 | total tries per task |
| `max_tokens` | 2000 | per answer |
| `temperature`, `seed` | 0, 0 | sent to the server |
| `thinking` | false | the model's native thinking mode |
| `workers` | 1 | tasks in flight; `mlx-lm` serves seeded requests one at a time, so this does not add speed |

## Extension points
| To add | Edit | Also |
|---|---|---|
| a model | new file in `configs/` | for a non-MLX server, start it and pass `--url` |
| a prompt | new entry in `PROMPTS` (never change one that has results) | tune on `split: dev` only |
| a retry strategy | new function in `STRATEGIES`, list it in `modes` | it receives the simulator message |
| a circuit family | a builder in `tasks.py`, appended to the end of `FAMILIES`; grids in both splits | a branch in `check.measure`, its op-amp rule, tests that a wrong circuit fails, `make dataset` |
| a new measurement (transient, noise) | the deck in `simulate.py` | keep the netlist whitelist: never pass model text through |
| a tolerance model | `TOLERANCE` / `perturb` in `montecarlo.py` | report it with the yield |

## Open questions
Each needs a config and one command: `scripts/reproduce.sh configs/<file>.json`.

1. **Does the content of feedback matter?** Add strategies that give only the failing quantity, only
   pass/fail per criterion, or the measured response curve as a table. Compare with McNemar on the
   shared first attempt.
2. **How many retries are worth it?** Set `attempts: 8`. Plot pass rate against attempt for each
   strategy and check for repeated identical answers. Going from 1 to 3 tries moved the 9B model from
   29 to 55 passes.
3. **Native thinking against a short written plan.** `thinking: true` with `max_tokens` of 4000 or
   more. Count tokens per solved task (`completion_tokens` is stored).
4. **Where does capability start?** Run the same config over a size ladder of one model family, and at
   8-bit against 4-bit to separate quantisation from size.
5. **Arithmetic or circuit knowledge?** Add a strategy or tool that evaluates expressions for the
   model, or give the governing formula in the request for one family. The gap tells which it lacks.
6. **Robust design.** Ask for a yield target in the request ("must still pass with 5% capacitors") and
   grade on yield. Does the model change topology or only values?
7. **Standard values.** Restrict parts to the E24 series and require one netlist. This turns one
   formula into a small search.
8. **Sampling.** At temperature 0.7, run several seeds (one config each) and report best-of-k. It
   needs no grader change.
9. **Harder circuits.** Multi-stage amplifiers with a gain-bandwidth limited op-amp (add the pole to
   the `opamp` subcircuit), higher-order filters, state-variable filters.
10. **Is the benchmark saturating or leaking?** Test values far outside the grids (for example
    33.7 kHz), and reworded requests.

## Good practice for this repo
- Choose prompts and strategies on the dev split; run test once per config and keep every result,
  including bad ones.
- The 60 original tasks are frozen by a test. Append new families; do not edit old ones.
- Report the interval, and the distinct-request score beside the task score.
- `make figures` after changing a result listed in `spicebench/figure.py`; a test fails on a stale one.
