"""Summarise result files: pass rates with intervals, paired feedback comparison, failures and yield."""
import argparse
import json
import re
from math import comb, sqrt
from pathlib import Path

from .check import check
from .montecarlo import circuit_yield
from .run import save
from .tasks import SPLITS

MODES = ("feedback", "blind_retry")


def wilson(k, n, z=1.959964):
    """95% Wilson score interval for k successes in n trials."""
    if not n:
        return 0.0, 0.0
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return max(0.0, centre - half), min(1.0, centre + half)


def mcnemar(only_a, only_b):
    """Exact two-sided McNemar p-value from the two discordant counts."""
    n = only_a + only_b
    if not n:
        return 1.0
    return min(1.0, 2 * sum(comb(n, i) for i in range(min(only_a, only_b) + 1)) / 2 ** n)


def paired_difference(only_a, only_b, n, z=1.959964):
    """Difference of two paired proportions and its 95% interval (Bonett and Price, 2012)."""
    if not n:
        return 0.0, -1.0, 1.0
    a, b = (only_a + 1) / (n + 2), (only_b + 1) / (n + 2)
    half = z * sqrt((a + b - (a - b) ** 2) / (n + 2))
    return (only_a - only_b) / n, max(-1.0, a - b - half), min(1.0, a - b + half)


def category(turn):
    message = turn["message"]
    if turn.get("finish_reason") == "length":
        return "ran out of tokens"
    if message == "no component lines found" or message.startswith(("unsupported line", "two components", "more than")):
        return "unreadable netlist"
    if message.startswith("simulation"):
        return "not connected / no output"
    if message.startswith(("use ", "every resistor", "this circuit must", "a resistive")):
        return "broke a design rule"
    return "simulates but misses the spec"


def rate(k, n):
    low, high = wilson(k, n)
    return f"{k}/{n} ({100 * k / n:.0f}%, {100 * low:.0f}–{100 * high:.0f})"


def table(header, rows):
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    return "\n".join(lines + ["| " + " | ".join(map(str, r)) + " |" for r in rows])


def passed(rows, index=-1):
    return sum(r["history"][index]["passed"] for r in rows)


def overall(results):
    rows = []
    for d in results:
        n = len(d["feedback"])
        a = [r["history"][-1]["passed"] for r in d["feedback"]]
        b = [r["history"][-1]["passed"] for r in d["blind_retry"]]
        only_fb, only_blind = sum(x and not y for x, y in zip(a, b)), sum(y and not x for x, y in zip(a, b))
        rows.append([d["model"], rate(passed(d["feedback"], 0), n), rate(sum(a), n), rate(sum(b), n),
                     f"{only_fb} / {only_blind}", f"{mcnemar(only_fb, only_blind):.3g}"])
    return table(["Model", "First try", "3 tries, feedback", "3 tries, blind", "Only feedback / only blind",
                  "McNemar p"], rows)


def distinct(results, tasks):
    """The same rates counting each distinct request once: repeated requests are not independent samples."""
    rows = []
    for d in results:
        seen = {}
        for mode in MODES:
            for r in d[mode]:
                seen.setdefault((mode, tasks[d["model"]][r["task"]].request), r)
        fb, blind = ([r for (m, _), r in seen.items() if m == mode] for mode in MODES)
        rows.append([d["model"], rate(passed(fb, 0), len(fb)), rate(passed(fb), len(fb)),
                     rate(passed(blind), len(blind))])
    return table(["Model, distinct requests", "First try", "3 tries, feedback", "3 tries, blind"], rows)


def by_family(d):
    kinds = dict.fromkeys((r["tier"], r["kind"]) for r in d["feedback"])
    rows = []
    for tier, kind in sorted(kinds, key=lambda k: k[0]):
        fb = [r for r in d["feedback"] if r["kind"] == kind]
        blind = [r for r in d["blind_retry"] if r["kind"] == kind]
        rows.append([tier, kind.replace("_", " "), f"{passed(fb, 0)}/{len(fb)}", f"{passed(fb)}/{len(fb)}",
                     f"{passed(blind)}/{len(blind)}"])
    return table(["Tier", "Family", "First try", "Feedback", "Blind"], rows)


def failures(results):
    names = ["simulates but misses the spec", "not connected / no output", "broke a design rule",
             "unreadable netlist", "ran out of tokens"]
    rows = []
    for d in results:
        turns = [r["history"][0] for r in d["feedback"] if not r["history"][0]["passed"]]
        rows.append([d["model"], len(turns)] + [sum(category(t) == c for t in turns) for c in names])
    return table(["Model", "Failed first tries"] + names, rows)


def after_first_failure(results):
    """Retry outcomes split by whether the failed first answer was cut off. Exploratory, not preregistered."""
    rows = []
    for d in results:
        for label, cut in (("ran out of tokens", True), ("complete but wrong", False)):
            counts = []
            for mode in MODES:
                failed = [r for r in d[mode] if not r["history"][0]["passed"]
                          and (r["history"][0].get("finish_reason") == "length") == cut]
                counts.append(f"{passed(failed)}/{len(failed)}")
            rows.append([d["model"], label] + counts)
    return table(["Model", "First answer", "Solved later, feedback", "Solved later, blind"], rows)


def paired(results):
    """Feedback against blind retry on the shared first answer, overall and by how that answer failed.

    The first row is the preregistered primary analysis of the confirm split; the others are secondary.
    """
    subsets = (("all tasks", lambda first: True),
               ("first answer complete but wrong",
                lambda first: not first["passed"] and first.get("finish_reason") != "length"),
               ("first answer cut off",
                lambda first: not first["passed"] and first.get("finish_reason") == "length"))
    rows = []
    for d in results:
        blind = {r["task"]: r for r in d["blind_retry"]}
        for label, keep in subsets:
            pairs = [(r["history"][-1]["passed"], blind[r["task"]]["history"][-1]["passed"])
                     for r in d["feedback"] if keep(r["history"][0])]
            only_fb, only_blind = sum(a and not b for a, b in pairs), sum(b and not a for a, b in pairs)
            diff, low, high = paired_difference(only_fb, only_blind, len(pairs))
            rows.append([d["model"], label, len(pairs), f"{only_fb} / {only_blind}",
                         f"{100 * diff:+.1f} ({100 * low:+.1f} to {100 * high:+.1f})",
                         f"{mcnemar(only_fb, only_blind):.3g}"])
    return table(["Model", "Tasks", "n", "Only feedback / only blind", "Feedback − blind, points (95%)",
                  "McNemar p"], rows)


def lenient(output):
    """Forgive two common format slips: a type letter before the name, and a space before the suffix."""
    output = re.sub(r"(?m)^(\s*)(?:[-*]\s+)?[RCLX]\s+(?=[RCLX]\w*\s)", r"\1", output)
    return re.sub(r"(?m)(\d)[ \t]+(meg|[fpnumk])$", r"\1\2", output)


def sensitivity(results, tasks):
    """What a more forgiving parser would change. Scores elsewhere use the strict one.

    Retry counts are lower bounds: with a pass recognised earlier, later turns would not have happened.
    """
    rows = []
    for d in results:
        def ok(row, turn):
            return turn["passed"] or check(tasks[d["model"]][row["task"]], lenient(turn["output"]))[0]

        first = sum(ok(r, r["history"][0]) for r in d["feedback"])
        final = [sum(any(ok(r, t) for t in r["history"]) for r in d[mode]) for mode in MODES]
        rows.append([d["model"], f"{passed(d['feedback'], 0)} → {first}"]
                    + [f"{passed(d[mode])} → {n}" for mode, n in zip(MODES, final)])
    return table(["Model, passes strict → lenient", "First try", "3 tries, feedback", "3 tries, blind"], rows)


def yields(d, tasks, samples):
    """Monte Carlo yield of every design that passed with feedback, beside the reference's yield."""
    out = {}
    for row in d["feedback"]:
        last = row["history"][-1]
        if last["passed"]:
            task = tasks[row["task"]]
            out[row["task"]] = {"kind": row["kind"], "model": circuit_yield(task, last["output"], samples),
                                "reference": circuit_yield(task, task.reference, samples)}
    return out


def yield_table(path, samples):
    stored = json.loads(path.read_text())
    rows = []
    for model, per_task in stored.items():
        if per_task:
            n = len(per_task)
            mean = {k: 100 * sum(v[k] for v in per_task.values()) / n for k in ("model", "reference")}
            robust = sum(v["model"] >= 0.95 for v in per_task.values())
            rows.append([model, n, f"{mean['model']:.1f}%", f"{mean['reference']:.1f}%", f"{robust}/{n}"])
        else:
            rows.append([model, 0, "–", "–", "–"])
    return table(["Model", "Passing designs", "Mean yield", "Reference yield, same tasks",
                  "Designs with yield ≥ 95%"], rows)


def verify(d, tasks):
    """Re-grade every stored answer and return the ones whose verdict no longer matches."""
    return [(mode, row["task"]) for mode in MODES for row in d[mode] for turn in row["history"]
            if check(tasks[row["task"]], turn["output"])[0] != turn["passed"]]


def regrade(d, tasks, note):
    """Apply the current grader to stored answers after a grader fix.

    A history ends at its first pass; turns the model took after that are kept under `after_pass`.
    """
    for mode in MODES:
        for row in d[mode]:
            history = row["history"] + row.pop("after_pass", [])
            for turn in history:
                turn["passed"], turn["message"] = check(tasks[row["task"]], turn["output"])
            end = next((i + 1 for i, t in enumerate(history) if t["passed"]), len(history))
            row["history"] = history[:end]
            if history[end:]:
                row["after_pass"] = history[end:]
    d.setdefault("regraded", []).append(note)
    return d


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("files", nargs="+")
    p.add_argument("--verify", action="store_true", help="re-grade stored answers with the current grader")
    p.add_argument("--regrade", metavar="REASON", help="rewrite the files' verdicts with the current grader")
    p.add_argument("--yield-out", help="run the Monte Carlo analysis and write it to this file")
    p.add_argument("--samples", type=int, default=100)
    a = p.parse_args()
    results = [json.loads(Path(f).read_text()) for f in a.files]
    splits = {name: {t.id: t for t in make()} for name, make in SPLITS.items()}
    tasks = {d["model"]: splits[d.get("split", "test")] for d in results}
    if a.regrade:
        for f, d in zip(a.files, results):
            save(f, regrade(d, splits[d.get("split", "test")], a.regrade))
    if a.verify:
        bad = {f: verify(d, splits[d.get("split", "test")]) for f, d in zip(a.files, results)}
        for name, mismatches in bad.items():
            print(f"{name}: {len(mismatches)} verdicts differ {mismatches[:5] if mismatches else ''}".rstrip())
        raise SystemExit(1 if any(bad.values()) else 0)
    print(overall(results), paired(results), distinct(results, tasks), failures(results), after_first_failure(results),
          sensitivity(results, tasks), sep="\n\n")
    for d in results:
        print(f"\n### {d['model']}\n{by_family(d)}")
    if a.yield_out:
        out = Path(a.yield_out)
        out.write_text(json.dumps({d["model"]: yields(d, tasks[d["model"]], a.samples) for d in results},
                                  indent=1) + "\n")
        print("\n" + yield_table(out, a.samples))


if __name__ == "__main__":
    main()
