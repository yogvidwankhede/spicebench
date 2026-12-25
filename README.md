# spicebench

Can a language model design a circuit that actually works? Each answer is simulated in ngspice and
graded on the measured response, not on how it looks.

60 tasks, 10 per family with randomised targets: voltage divider, low-pass, high-pass, band-pass,
inverting and non-inverting amplifier. Failed designs can be retried twice, either with the
simulator's measurement as feedback or with only "that is not correct".

Model text is never passed to the simulator: a netlist can run shell commands, so only R, C, L and
the provided op-amp are parsed and each line is rebuilt. Every task has a reference solution that
must pass, and a wrong circuit must fail.

## Results so far: small models solve nothing
| Model (local, temperature 0) | First try | After 3 tries, with feedback | After 3 tries, without |
|---|---|---|---|
| Qwen3-0.6B (4-bit MLX) | 0/60 | 0/60 | 0/60 |
| Qwen3.5-2B (BF16 GGUF) | 0/60 | 0/60 | 0/60 |

Typical failures: the 2B model often never connects anything to the `out` node, and the 0.6B model
copies the format example or returns nothing usable. So this run cannot yet say whether simulator
feedback helps. That needs a model able to solve some tasks.

The system prompt was revised once, after the first run showed the 0.6B model copying a format
line. Both rounds scored 0; the first is kept in `results/first_prompt/`.

## Run
    brew install ngspice
    # start any OpenAI-compatible server, for example:
    llama-server -m model.gguf --port 8090 --jinja
    python -m spicebench.run --model local --name my-model

## Limits
Textbook circuits, ideal components, 60 tasks, no larger model evaluated yet.
