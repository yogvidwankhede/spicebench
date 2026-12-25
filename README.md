# spicebench

Can a language model design a circuit that actually works? Each answer is simulated in ngspice and
graded on the measured response, not on how it looks.

100 tasks in ten families with randomised targets, from voltage dividers to Butterworth and notch
filters ([dataset card](DATASET.md)). Failed designs can be retried twice, either with the simulator's
measurement as feedback or with only "that is not correct". Designs that pass can also be checked
against component tolerances by Monte Carlo.

Model text is never passed to the simulator: a netlist can run shell commands, so only R, C, L and
the provided op-amp are parsed and each line is rebuilt. Every task has a reference solution that
must pass, and a wrong circuit must fail.

## Results so far
The only finished runs used an earlier prompt that demanded code only, with 300 output tokens, on
the original 60 tasks. Every model scored 0/60 in every mode:

| Model (local, temperature 0) | First try | After 3 tries, with feedback | After 3 tries, without |
|---|---|---|---|
| Qwen3-0.6B (4-bit MLX) | 0/60 | 0/60 | 0/60 |
| Qwen3.5-2B (BF16 GGUF) | 0/60 | 0/60 | 0/60 |
| Qwen3.5-9B (4-bit MLX) | 0/60 | 0/60 | 0/60 |

Those scores measured the harness as much as the models: a format example in the prompt was being
copied, and there was no room to reason. Both are fixed, but the new prompt has not been run on the
test set yet. The old answers are in `results/first_prompt/` and `results/second_prompt/`.

## Run
    brew install ngspice
    make test                  # no model needed
    make verify                # re-grade every saved answer
    make reproduce CONFIG=configs/qwen3.5-9b-4bit.json   # Apple silicon, needs mlx-lm

For another OpenAI-compatible server (llama.cpp, vLLM), start it and run
`python -m spicebench.run configs/<file>.json --url http://127.0.0.1:8090`.

To continue the research, see [RESEARCH.md](RESEARCH.md).

## Limits
Textbook circuits with ideal components, small-signal AC only. See the dataset card.
