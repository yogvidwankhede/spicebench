# Preregistration: does simulator feedback beat blind retry?

Written and committed on 2026-12-28, before any model saw the confirm split. Results will be added
to REPORT.md. Any departure from this plan will be listed there.

## Why

On the test split (100 tasks, 2,000 tokens per answer) Qwen3.5-9B solved 55 tasks with simulator
feedback and 53 with blind retry: 11 tasks only with feedback, 9 only blind, exact McNemar p = 0.82.
That run was too small to detect a difference of a few points, and 59 of its 71 failed first answers
were cut off by the token budget.

## Hypothesis

H1: after a failed first answer, telling the model what the simulator measured solves a different
share of tasks than asking it to try again without that information. H0: the two shares are equal.

## Design

| | |
|---|---|
| Tasks | confirm split, `confirm_set(per_family=40, seed=2026)`: 400 distinct requests, 10 families interleaved, no request shared with dev or test |
| Model (primary) | `mlx-community/Qwen3.5-9B-4bit`, pinned revision in `configs/confirm-9b.json` |
| Prompt | `reasoning-v5`, unchanged since it was frozen for the test run |
| Conditions | `feedback` and `blind_retry`, up to 3 attempts, sharing the first answer |
| Sampling | temperature 0, seed 0, thinking off, 8 concurrent requests (see Amendments) |
| Token budget | 4,000 per answer |
| Outcome | a task is solved if any of its attempts passes the grader |

## Analysis

* **Primary:** exact two-sided McNemar test on solved/unsolved, feedback against blind retry, all
  tasks run, alpha = 0.05. The paired difference is reported with its Bonett-Price 95% interval
  whatever the p-value is.
* **Secondary, descriptive:** the same table for tasks whose first answer was complete but wrong and
  for tasks whose first answer was cut off. No correction for multiple comparisons; these cannot
  overturn the primary result.
* **Second model:** `mlx-community/Qwen3.5-2B-4bit` (`configs/confirm-2b.json`) on the first tasks of
  the same split, only if time remains after the primary run. Reported separately, not pooled.

## Sample size and stopping

The smallest difference worth detecting is 10 points, planned as 15% of tasks solved only with
feedback and 5% only blind. The exact test then has 80% power at 170 tasks and 87.5% at 200
(`python -m spicebench.power --feedback 0.15 --blind 0.05 --n 200`).

* Planned: the **first 200 tasks** of the split.
* The run goes in blocks of 20 tasks (2 per family) on a machine shared with other jobs. No new block
  starts after 08:00 US Central on 2026-12-28. If fewer than 200 tasks are done then, the completed
  blocks are analysed as they are and the shortfall is reported. At 120 tasks power would be 63%.
* Stopping depends only on the task count and the clock. The p-value is computed once, after the
  last block.

## What the pilot showed

30 dev tasks at 4,000 tokens (`results/pilot/`) were used to choose the token budget and estimate
run time, about 2 minutes per task at 4 concurrent requests. First answers were cut off in 12 of 30
tasks. Feedback and blind retry each solved 21 of 30, with no task solved by only one of them. The
pilot is too small to change the effect size planned for. The dev split was also used to tune the
prompt, so its pass rates should not be read as estimates.

## Amendments

**2026-12-28, about 05:30, before any task had a saved outcome.** The model server died partway
through each of the first three blocks and the runner, which saved only finished tasks, kept nothing.

* Every reply is now written to disk as it arrives, and a restarted run reuses it.
* Concurrent requests: 8 changed to 1. `mlx-lm` does not batch requests that set a seed, so they were
  always served one at a time; the earlier runs were serial too, whatever their `workers` setting.
* The clock limit moves from 08:00 to 12:00 US Central on 2026-12-28, because the crashes used up
  most of the first window. No outcome had been seen when this was changed.
