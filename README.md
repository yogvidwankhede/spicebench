# spicebench

A benchmark that asks a language model to design analog circuits and grades each design by simulating
it in ngspice and measuring the response.

[![ci](https://github.com/yogvidwankhede/spicebench/actions/workflows/ci.yml/badge.svg)](https://github.com/yogvidwankhede/spicebench/actions/workflows/ci.yml)

100 tasks in ten families with randomised targets, from voltage dividers to Butterworth and notch
filters ([dataset card](DATASET.md)). A failed design can be retried twice, with either the
simulator's measurement as feedback or only "that is not correct".

## Results
Test split, temperature 0, thinking mode off, 2000 tokens per answer, one run per model. Intervals are
95% Wilson.

![Pass rates on the test split](figures/test.svg)

| Model (4-bit MLX) | First try | 3 tries, simulator feedback | 3 tries, blind retry |
|---|---|---|---|
| Qwen3.5-9B | 29/100 (21–39%) | 55/100 (45–64%) | 53/100 (43–62%) |
| Qwen3.5-0.8B | 0/100 (0–4%) | 0/100 (0–4%) | 0/100 (0–4%) |
| Qwen3-0.6B | 0/100 (0–4%) | 0/100 (0–4%) | 0/100 (0–4%) |

- **Retrying helps the 9B model; the simulator's feedback was not shown to.** 55 against 53 passes;
  feedback alone solved 11 tasks, blind retry alone 9 (exact McNemar p = 0.82).
- **The token limit is the main failure.** 59 of the 9B model's 71 failed first answers ran out of
  tokens before giving a netlist.
- **Hard families stay unsolved.** With feedback the 9B model passes 10/10 dividers and low-pass
  filters, 1/10 band-pass, and 0/10 Butterworth and notch filters.

The 100 tasks hold 66 distinct requests; counted once each, the 9B scores are 18/66, 35/66 and 36/66.
Full tables, prompt history and failure analysis are in the [report](REPORT.md).

## How it works
```mermaid
flowchart LR
    T["tasks.py<br/>request + target"] --> R["run.py"]
    R -->|prompt| M["model server<br/>OpenAI-compatible"]
    M -->|answer text| P["netlist.py<br/>keep only R, C, L, op-amp"]
    P --> C["check.py<br/>design rules"]
    C --> S["simulate.py<br/>ngspice AC sweep"]
    S -->|pass, or what was measured| R
    R --> J[("results/*.json")]
    J --> A["report.py, figure.py<br/>montecarlo.py"]
```

Model text is never passed to the simulator: a netlist can run shell commands, so only R, C, L and the
provided op-amp are parsed and each line is rebuilt. Every task has a reference solution that must
pass, and a wrong circuit must fail.

## Quickstart
Needs Python 3 (CI uses 3.12) and ngspice (`brew install ngspice`, or `apt-get install ngspice`). No
Python packages are needed to test or to check the saved results.

```bash
git clone https://github.com/yogvidwankhede/spicebench
cd spicebench
make test      # unit tests, including every reference solution in ngspice
make verify    # re-grade every saved answer and print the tables
```

To run a model (Apple silicon with `mlx-lm` installed; the model is downloaded if not cached):

```bash
make reproduce CONFIG=configs/qwen3.5-9b-4bit.json
```

The 9B test run took about 2.5 hours on an M4 Max with 36 GB. Output goes to `results/reproduced/`.
Requests are batched (4 at a time), so a rerun need not match the saved answers byte for byte. For
another OpenAI-compatible server, start it and run
`python3 -m spicebench.run configs/<file>.json --url http://127.0.0.1:8090`.

## Limitations and negative results
- One 9B model produced every pass, from one run at temperature 0. Nothing here ranks model families.
- Earlier prompts scored 0/60 on all three models tried, including the 9B. Those scores came largely
  from the harness: a format example was copied and there was no room to reason.
- The dev split flattered the final prompt: 14/30 first try on dev, 29/100 on test.
- Monte Carlo tolerance analysis did not separate designs: all 55 passing designs, and the references
  for the same tasks, kept passing in every sampled copy.
- The strict parser rejects some readable answers. A forgiving one would raise the 9B first-try score
  from 29 to 32; headline numbers use the strict one.
- Textbook circuits with ideal parts, small-signal AC only ([dataset card](DATASET.md)).

## Repository
| Path | Contents |
|---|---|
| `spicebench/` | tasks, grader, runner, reports (standard library only) |
| `configs/` | one file per experiment |
| `results/` | every answer of every run, verbatim, with its config and prompt |
| `data/` | the test and dev tasks as JSON lines |
| [REPORT.md](REPORT.md) | method, results and analysis |
| [RESEARCH.md](RESEARCH.md) | open questions, extension points, how to run the next experiment |
| [DATASET.md](DATASET.md) | task families and pass criteria |
