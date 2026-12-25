"""Ask a model for each circuit, simulate it, and let it retry with the simulator's feedback."""
import argparse
import json
import time
import urllib.request

from .check import check
from .tasks import generate

SYSTEM = """You design analog circuits. Answer with one code block of SPICE component lines and nothing else.
Each line is a name, its nodes, then a value: resistors start with R, capacitors with C, inductors with L.
An op-amp line is a name starting with X, the + input, the - input, the output, then the word opamp.
The input node is `in`, the output node is `out`, ground is `0`. The source is already connected to `in`:
do not add sources or dot commands. Suffixes: m is milli, meg is mega.

Format example only, not a solution to any task:
```
R1 in a 4.7k
C1 a 0 22n
X1 a out out opamp
```"""


def chat(url, model, messages):
    body = {"model": model, "messages": messages, "temperature": 0, "max_tokens": 300,
            "chat_template_kwargs": {"enable_thinking": False}}
    request = urllib.request.Request(url + "/v1/chat/completions", json.dumps(body).encode(),
                                     {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=600) as response:
        return json.load(response)["choices"][0]["message"].get("content") or ""


def solve(url, model, task, attempts, feedback):
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": task.request}]
    history = []
    for _ in range(attempts):
        output = chat(url, model, messages)
        passed, message = check(task, output)
        history.append({"output": output, "passed": passed, "message": message})
        if passed:
            break
        note = f"Simulation result: {message}. Fix the circuit." if feedback else "That is not correct. Try again."
        messages += [{"role": "assistant", "content": output}, {"role": "user", "content": note}]
    return history


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--url", default="http://127.0.0.1:8090")
    p.add_argument("--model", required=True)
    p.add_argument("--name", required=True, help="label used in results")
    p.add_argument("--attempts", type=int, default=3)
    a = p.parse_args()
    out = {"model": a.name, "attempts": a.attempts}
    for feedback in (True, False):
        start, rows = time.time(), []
        for task in generate():
            rows.append({"task": task.id, "kind": task.kind,
                         "history": solve(a.url, a.model, task, a.attempts, feedback)})
        mode = "feedback" if feedback else "blind_retry"
        out[mode] = rows
        first = sum(r["history"][0]["passed"] for r in rows)
        final = sum(r["history"][-1]["passed"] for r in rows)
        print(f"{a.name} {mode}: first {first}/{len(rows)}, after retries {final}/{len(rows)}, "
              f"{time.time() - start:.0f}s", flush=True)
        with open(f"results/{a.name}.json", "w") as f:
            json.dump(out, f, indent=1)


if __name__ == "__main__":
    main()
