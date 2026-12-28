# spicebench

A benchmark that asks a language model to design analog circuits and grades each design by simulating
it in ngspice and measuring the response.

[![ci](https://github.com/yogvidwankhede/spicebench/actions/workflows/ci.yml/badge.svg)](https://github.com/yogvidwankhede/spicebench/actions/workflows/ci.yml)

100 tasks in ten families with randomised targets, from voltage dividers to Butterworth and notch
filters ([dataset card](DATASET.md)). A failed design can be retried twice, with either the
simulator's measurement as feedback or only "that is not correct".

## Results
### Does simulator feedback beat blind retry?
A [preregistered](PREREGISTRATION.md) run on 100 new tasks, Qwen3.5-9B, 4000 tokens per answer:

| First try | 3 tries, simulator feedback | 3 tries, blind retry | Feedback − blind | McNemar p |
|---|---|---|---|---|
| 45/100 | 61/100 | 60/100 | +1 point (95% interval −4.8 to +6.7) | 1 |

No difference was found. The plan was 200 tasks and 100 were run before the time limit, so power for
the planned 10-point difference was 54%, not 87.5%. The interval does not reach 10 points. In 46 of
the 55 failed first answers the model ran out of tokens, which leaves the simulator nothing to report:
this says little about feedback on complete but wrong circuits (9 tasks).

### Test split
Temperature 0, thinking mode off, 2000 tokens per answer, one run per model. Intervals are 95% Wilson.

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
A rerun need not match the saved answers byte for byte. For
another OpenAI-compatible server, start it and run
`python3 -m spicebench.run configs/<file>.json --url http://127.0.0.1:8090`.

## Limitations and negative results
- One 9B model produced every pass, at temperature 0, one run per split. Nothing here ranks model families.
- Earlier prompts scored 0/60 on all three models tried, including the 9B. Those scores came largely
  from the harness: a format example was copied and there was no room to reason.
- The dev split flattered the final prompt: 14/30 first try on dev, 29/100 on test.
- Monte Carlo tolerance analysis rarely separates designs. On test, all 55 passing designs kept
  passing in every sampled copy; on the confirm tasks, 4 of 61 fell below 95% yield (references: 100%).
- The strict parser rejects some readable answers. A forgiving one would raise the 9B first-try score
  from 29 to 32; headline numbers use the strict one.
- Textbook circuits with ideal parts, small-signal AC only ([dataset card](DATASET.md)).

## Repository
| Path | Contents |
|---|---|
| `spicebench/` | tasks, grader, runner, reports (standard library only) |
| `configs/` | one file per experiment |
| `results/` | every answer of every run, verbatim, with its config and prompt |
| `data/` | the test, dev and confirm tasks as JSON lines |
| [REPORT.md](REPORT.md) | method, results and analysis |
| [RESEARCH.md](RESEARCH.md) | open questions, extension points, how to run the next experiment |
| [DATASET.md](DATASET.md) | task families and pass criteria |


## License and terms
The code, tasks and documentation are under the [Apache License 2.0](LICENSE). To cite the benchmark,
see [CITATION.cff](CITATION.cff).

No third-party dataset is included: the tasks are generated by `spicebench/tasks.py`. `results/` holds
text written by Qwen models, whose weights (published under Apache 2.0) are not included here. ngspice
and `mlx-lm` are separate tools with their own licenses and are not bundled.
