"""Ask a model for each circuit, simulate it, and let it retry with or without the simulator's feedback."""
import argparse
import hashlib
import json
import os
import platform
import subprocess
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict
from importlib import metadata

from .check import check
from .prompts import PROMPTS, STRATEGIES
from .tasks import SPLITS

DEFAULTS = {"name": None, "model": None, "revision": None, "split": "test", "prompt": "reasoning-v5",
            "modes": ["feedback", "blind_retry"], "attempts": 3, "max_tokens": 2000, "temperature": 0,
            "seed": 0, "workers": 1, "thinking": False}


def chat(url, server_model, messages, config):
    body = {"model": server_model, "messages": messages, "temperature": config["temperature"],
            "seed": config["seed"], "max_tokens": config["max_tokens"],
            "chat_template_kwargs": {"enable_thinking": config["thinking"]}}
    request = urllib.request.Request(url + "/v1/chat/completions", json.dumps(body).encode(),
                                     {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=1800) as response:
        reply = json.load(response)
    choice = reply["choices"][0]
    turn = {"output": choice["message"].get("content") or "", "finish_reason": choice.get("finish_reason"),
            "completion_tokens": (reply.get("usage") or {}).get("completion_tokens")}
    if choice["message"].get("reasoning"):
        turn["reasoning"] = choice["message"]["reasoning"]
    return turn


def attempt(ask, task, messages):
    turn = ask(messages)
    turn["passed"], turn["message"] = check(task, turn["output"])
    return turn


def solve(ask, task, attempts, prompt="reasoning-v5", modes=("feedback", "blind_retry")):
    """All strategies share the first attempt, so they differ only in what the model is told after it."""
    start = [{"role": "system", "content": PROMPTS[prompt]}, {"role": "user", "content": task.request}]
    first = attempt(ask, task, start)
    histories = {}
    for mode in modes:
        messages, history = list(start), [first]
        while not history[-1]["passed"] and len(history) < attempts:
            messages = messages + [{"role": "assistant", "content": history[-1]["output"]},
                                   {"role": "user", "content": STRATEGIES[mode](history[-1]["message"])}]
            history.append(attempt(ask, task, messages))
        histories[mode] = history
    return histories


def cached(ask, path, config):
    """Keep every reply on disk, so a crashed server costs only the request that was in flight."""
    settings = [config.get(k) for k in ("model", "revision", "temperature", "seed", "max_tokens", "thinking")]
    replies = {}
    if os.path.exists(path):
        with open(path) as f:
            for line in f:
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:  # half-written when the run was killed
                    continue
                replies[row["key"]] = row["turn"]
    lock = threading.Lock()

    def answer(messages):
        key = hashlib.sha256(json.dumps([settings, messages]).encode()).hexdigest()
        if key not in replies:
            began = time.time()
            turn = ask(messages)
            with lock:
                os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
                with open(path, "a") as f:
                    f.write("\n" + json.dumps({"key": key, "turn": turn}))
                replies[key] = turn
            print(f"  reply: {turn['completion_tokens']} tokens, {turn['finish_reason']}, "
                  f"{time.time() - began:.0f}s", flush=True)
        return dict(replies[key])

    return answer


def environment():
    """Versions that can change a result. No host names or paths."""
    env = {"python": platform.python_version(), "machine": platform.machine(), "system": platform.system()}
    banner = subprocess.run(["ngspice", "-v"], capture_output=True, text=True).stdout
    env["ngspice"] = next((w for w in banner.split() if w.startswith("ngspice-")), "unknown")
    for package in ("mlx", "mlx-lm"):
        try:
            env[package] = metadata.version(package)
        except metadata.PackageNotFoundError:
            pass
    return env


def save(path, data):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path + ".tmp", "w") as f:
        json.dump(data, f, indent=1)
        f.write("\n")
    os.replace(path + ".tmp", path)


def load_config(path, overrides):
    config = dict(DEFAULTS)
    if path:
        with open(path) as f:
            given = json.load(f)
        unknown = set(given) - set(DEFAULTS)
        if unknown:
            raise SystemExit(f"unknown config keys: {sorted(unknown)}")
        config.update(given)
    config.update({k: v for k, v in overrides.items() if v is not None})
    if not config["name"]:
        raise SystemExit("give a config file with a name, or --name")
    return config


def resume(path, config):
    """Rows already in the output file, if it was produced by the same experiment."""
    if not os.path.exists(path):
        return {}
    with open(path) as f:
        old = json.load(f)
    # workers only changes speed, so a run may be resumed with a different number
    keys = set(DEFAULTS) - {"workers"}
    previous = old.get("config", {})
    if any(previous.get(k) != config[k] for k in keys):
        raise SystemExit(f"{path} holds a different experiment; choose another --out or remove it")
    rows = {}
    for mode in config["modes"]:
        for row in old.get(mode, []):
            rows.setdefault(row["task"], {})[mode] = row
    return {task: modes for task, modes in rows.items() if len(modes) == len(config["modes"])}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("config", nargs="?", help="experiment file, see configs/")
    p.add_argument("--url", default="http://127.0.0.1:8090")
    p.add_argument("--server-model", default="default_model", help="model field sent to the server")
    p.add_argument("--name")
    p.add_argument("--split", choices=list(SPLITS))
    p.add_argument("--prompt", choices=sorted(PROMPTS))
    p.add_argument("--workers", type=int)
    p.add_argument("--out", help="default: results/<name>.json")
    p.add_argument("--limit", type=int, help="stop after this many new tasks; run again to continue")
    a = p.parse_args()
    config = load_config(a.config, {k: getattr(a, k) for k in ("name", "split", "prompt", "workers")})
    tasks = SPLITS[config["split"]]()
    path = a.out or f"results/{config['name']}.json"
    done = resume(path, config)
    prompt = PROMPTS[config["prompt"]]
    out = {"model": config["name"], "split": config["split"], "config": config, "environment": environment(),
           "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest()[:12], "system_prompt": prompt}

    ask = cached(lambda messages: chat(a.url, a.server_model, messages, config), path + ".replies.jsonl", config)

    def run_one(task):
        histories = solve(ask, task, config["attempts"], config["prompt"], config["modes"])
        return task.id, {mode: {"task": task.id, "kind": task.kind, "tier": task.tier,
                                "spec": asdict(task)["target"], "history": h} for mode, h in histories.items()}

    def write():
        out.update({m: [done[t.id][m] for t in tasks if t.id in done] for m in config["modes"]})
        save(path, out)

    began = time.time()
    todo = [t for t in tasks if t.id not in done][:a.limit]
    with ThreadPoolExecutor(config["workers"]) as pool:
        for future in as_completed([pool.submit(run_one, t) for t in todo]):
            task_id, rows = future.result()
            done[task_id] = rows
            write()
            verdicts = ", ".join(f"{m} {r['history'][-1]['passed']}" for m, r in rows.items())
            first = next(iter(rows.values()))["history"][0]["passed"]
            print(f"{len(done)}/{len(tasks)} {task_id}: first {first}, {verdicts}", flush=True)
    write()
    for mode in config["modes"]:
        first = sum(r["history"][0]["passed"] for r in out[mode])
        final = sum(r["history"][-1]["passed"] for r in out[mode])
        print(f"{config['name']} {mode}: first {first}/{len(out[mode])}, after retries {final}/{len(out[mode])}")
    if len(done) < len(tasks):
        print(f"stopped at {len(done)}/{len(tasks)} tasks")
    print(f"wall time {time.time() - began:.0f}s")


if __name__ == "__main__":
    main()
