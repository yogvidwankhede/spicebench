"""Circuit design tasks: randomised targets, a reference solution and the spec that is measured.

The splits draw targets from disjoint grids, so no request appears in two of them. The dev split is
for prompt work, the test split for the headline numbers, and the confirm split for the preregistered
feedback experiment (PREREGISTRATION.md).
"""
import math
import random
from dataclasses import dataclass

GRIDS = {
    "test": {
        "ratio": [0.1, 0.2, 0.25, 0.3, 0.4, 0.5, 0.6, 0.7, 0.75, 0.8, 0.9],
        "freq": [100, 200, 500, 1000, 2000, 5000, 10000, 20000],
        "inverting": [2, 4, 5, 10, 15, 20, 47, 100],
        "noninverting": [2, 3, 4, 5, 11, 21, 51, 101],
        "rlc_freq": [500, 1000, 2000, 5000, 10000],
        "q": [2, 5, 10],
        "load": [4700, 10000],
        "active_gain": [2, 5, 10, 20],
    },
    "dev": {
        "ratio": [0.15, 0.35, 0.45, 0.55, 0.65, 0.85],
        "freq": [150, 300, 700, 1500, 3000, 7000, 15000, 30000],
        "inverting": [3, 6, 8, 12, 25, 33, 68],
        "noninverting": [6, 8, 13, 16, 31, 68],
        "rlc_freq": [700, 1500, 3000, 7000],
        "q": [3, 4, 8],
        "load": [2200, 6800],
        "active_gain": [3, 4, 8, 16],
    },
}


def _unused(key, values):
    taken = set(GRIDS["test"][key]) | set(GRIDS["dev"][key])
    return [v for v in values if v not in taken]


GRIDS["confirm"] = {
    "ratio": _unused("ratio", [x / 100 for x in range(12, 89)]),
    "freq": _unused("freq", sorted({int(float(f"{100 * 1.07 ** k:.2g}")) for k in range(1, 85)})),
    "inverting": _unused("inverting", range(2, 100)),
    "noninverting": _unused("noninverting", range(2, 100)),
    "rlc_freq": _unused("rlc_freq", [400, 600, 800, 900, 1100, 1200, 1300, 1600, 1800, 2200,
                                     2500, 2800, 3500, 4000, 4500, 5500, 6000, 7500, 8000, 9000]),
    "q": _unused("q", [6, 7, 9]),
    "load": _unused("load", [3300, 5600, 8200]),
    "active_gain": _unused("active_gain", [6, 7, 9, 11, 12, 14, 15, 18]),
}


@dataclass(frozen=True)
class Task:
    id: str
    kind: str
    target: dict
    request: str
    reference: str
    tier: int = 1
    load: float = 0.0  # resistor already connected from `out` to ground, 0 for none


def _cap(f, r=10_000.0):
    return 1 / (2 * math.pi * f * r)


def _divider(r, i, g):
    ratio = r.choice(g["ratio"])
    total = 10_000
    return Task(f"divider-{i}", "divider", {"ratio": ratio},
                f"Design a resistive voltage divider whose output is {ratio} times the input. "
                "The total resistance seen by the source must be between 1k and 100k ohm.",
                f"R1 in out {total * (1 - ratio):.6g}\nR2 out 0 {total * ratio:.6g}")


def _lowpass(r, i, g):
    f = r.choice(g["freq"])
    return Task(f"lowpass-{i}", "lowpass", {"f": f},
                f"Design a passive low-pass filter with a -3 dB cutoff at {f} Hz and about 0 dB at low frequencies.",
                f"R1 in out 10k\nC1 out 0 {_cap(f):.6g}")


def _highpass(r, i, g):
    f = r.choice(g["freq"])
    return Task(f"highpass-{i}", "highpass", {"f": f},
                f"Design a passive high-pass filter with a -3 dB cutoff at {f} Hz and about 0 dB at high frequencies.",
                f"C1 in out {_cap(f):.6g}\nR1 out 0 10k")


def _inverting(r, i, g):
    gain = r.choice(g["inverting"])
    return Task(f"inverting-{i}", "inverting", {"gain": gain},
                f"Design an inverting amplifier with a voltage gain of -{gain} using one op-amp. "
                "Every resistor must be at least 1k ohm.",
                f"R1 in n 1k\nR2 n out {gain}k\nX1 0 n out opamp")


def _noninverting(r, i, g):
    gain = r.choice(g["noninverting"])
    return Task(f"noninverting-{i}", "noninverting", {"gain": gain},
                f"Design a non-inverting amplifier with a voltage gain of +{gain} using one op-amp. "
                "Every resistor must be at least 1k ohm.",
                f"R1 n 0 1k\nR2 n out {gain - 1}k\nX1 in n out opamp")


def _rlc(r, g):
    f, q = r.choice(g["rlc_freq"]), r.choice(g["q"])
    res = 100.0
    inductance = q * res / (2 * math.pi * f)
    return f, q, res, inductance, 1 / ((2 * math.pi * f) ** 2 * inductance)


def _bandpass(r, i, g):
    f, q, res, inductance, capacitance = _rlc(r, g)
    return Task(f"bandpass-{i}", "bandpass", {"f": f, "q": q},
                f"Design a passive RLC band-pass filter centred at {f} Hz with a quality factor of {q} "
                "and about 0 dB gain at the centre.",
                f"L1 in a {inductance:.6g}\nC1 a out {capacitance:.6g}\nR1 out 0 {res:g}")


def _loaded_divider(r, i, g):
    ratio, load = r.choice(g["ratio"]), r.choice(g["load"])
    total = 2000
    bottom = 1 / (1 / (total * ratio) - 1 / load)
    return Task(f"loaded-divider-{i}", "loaded_divider", {"ratio": ratio},
                f"A {load} ohm load resistor is already connected from `out` to ground. Do not add it again. "
                f"Design a resistive divider so that the output, with that load attached, is {ratio} times the "
                "input. The total resistance seen by the source must be between 1k and 100k ohm.",
                f"R1 in out {total * (1 - ratio):.6g}\nR2 out 0 {bottom:.6g}", tier=2, load=load)


def _active_lowpass(r, i, g):
    f, gain = r.choice(g["freq"]), r.choice(g["active_gain"])
    return Task(f"active-lowpass-{i}", "active_lowpass", {"f": f, "gain": gain},
                f"Using one op-amp, design an inverting first-order low-pass amplifier with a low-frequency gain "
                f"of -{gain} and a -3 dB cutoff at {f} Hz. Every resistor must be at least 1k ohm.",
                f"R1 in n 1k\nR2 n out {gain}k\nC1 n out {_cap(f, gain * 1000):.6g}\nX1 0 n out opamp", tier=2)


def _butterworth(r, i, g):
    f = r.choice(g["freq"])
    c = _cap(f)
    return Task(f"butterworth-{i}", "butterworth", {"f": f},
                f"Design a second-order Butterworth low-pass filter with a -3 dB cutoff at {f} Hz and 0 dB "
                "passband gain. You may use at most one op-amp. Every resistor must be at least 1k ohm.",
                f"R1 in a 10k\nR2 a b 10k\nC1 a out {c * math.sqrt(2):.6g}\nC2 b 0 {c / math.sqrt(2):.6g}\n"
                "X1 b out out opamp", tier=3)


def _notch(r, i, g):
    f, q, res, inductance, capacitance = _rlc(r, g)
    return Task(f"notch-{i}", "notch", {"f": f, "q": q},
                f"Design a passive RLC band-stop (notch) filter centred at {f} Hz with a quality factor of {q} "
                "and about 0 dB gain far from the centre.",
                f"R1 in out {res:g}\nL1 out a {inductance:.6g}\nC1 a 0 {capacitance:.6g}", tier=3)


# Order matters: the RNG is shared, so new families go at the end to keep earlier tasks unchanged.
FAMILIES = [_divider, _lowpass, _highpass, _inverting, _noninverting, _bandpass,
            _loaded_divider, _active_lowpass, _butterworth, _notch]


def generate(per_family=10, seed=11, split="test"):
    r = random.Random(seed)
    return [make(r, i, GRIDS[split]) for make in FAMILIES for i in range(per_family)]


def dev_set(per_family=3):
    return generate(per_family=per_family, seed=99, split="dev")


def confirm_set(per_family=40, seed=2026):
    """Distinct requests only, one family after another, so every prefix is balanced across families."""
    r = random.Random(seed)
    tasks, seen = [], set()
    for i in range(per_family):
        for make in FAMILIES:
            while (task := make(r, i, GRIDS["confirm"])).request in seen:
                pass
            seen.add(task.request)
            tasks.append(task)
    return tasks


SPLITS = {"test": generate, "dev": dev_set, "confirm": confirm_set}
