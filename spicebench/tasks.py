"""Circuit design tasks with randomised targets, a reference solution and the measured spec."""
import math
import random
from dataclasses import dataclass


@dataclass(frozen=True)
class Task:
    id: str
    kind: str
    target: dict
    request: str
    reference: str


def _cap(f, r=10_000.0):
    return 1 / (2 * math.pi * f * r)


def _divider(r, i):
    ratio = r.choice([0.1, 0.2, 0.25, 0.3, 0.4, 0.5, 0.6, 0.7, 0.75, 0.8, 0.9])
    total = 10_000
    return Task(f"divider-{i}", "divider", {"ratio": ratio},
                f"Design a resistive voltage divider whose output is {ratio} times the input. "
                "The total resistance seen by the source must be between 1k and 100k ohm.",
                f"R1 in out {total * (1 - ratio):.6g}\nR2 out 0 {total * ratio:.6g}")


def _lowpass(r, i):
    f = r.choice([100, 200, 500, 1000, 2000, 5000, 10000, 20000])
    return Task(f"lowpass-{i}", "lowpass", {"f": f},
                f"Design a passive low-pass filter with a -3 dB cutoff at {f} Hz and about 0 dB at low frequencies.",
                f"R1 in out 10k\nC1 out 0 {_cap(f):.6g}")


def _highpass(r, i):
    f = r.choice([100, 200, 500, 1000, 2000, 5000, 10000, 20000])
    return Task(f"highpass-{i}", "highpass", {"f": f},
                f"Design a passive high-pass filter with a -3 dB cutoff at {f} Hz and about 0 dB at high frequencies.",
                f"C1 in out {_cap(f):.6g}\nR1 out 0 10k")


def _inverting(r, i):
    g = r.choice([2, 4, 5, 10, 15, 20, 47, 100])
    return Task(f"inverting-{i}", "inverting", {"gain": g},
                f"Design an inverting amplifier with a voltage gain of -{g} using one op-amp. "
                "Every resistor must be at least 1k ohm.",
                f"R1 in n 1k\nR2 n out {g}k\nX1 0 n out opamp")


def _noninverting(r, i):
    g = r.choice([2, 3, 4, 5, 11, 21, 51, 101])
    return Task(f"noninverting-{i}", "noninverting", {"gain": g},
                f"Design a non-inverting amplifier with a voltage gain of +{g} using one op-amp. "
                "Every resistor must be at least 1k ohm.",
                f"R1 n 0 1k\nR2 n out {g - 1}k\nX1 in n out opamp")


def _bandpass(r, i):
    f = r.choice([500, 1000, 2000, 5000, 10000])
    q = r.choice([2, 5, 10])
    res = 100.0
    inductance = q * res / (2 * math.pi * f)
    capacitance = 1 / ((2 * math.pi * f) ** 2 * inductance)
    return Task(f"bandpass-{i}", "bandpass", {"f": f, "q": q},
                f"Design a passive RLC band-pass filter centred at {f} Hz with a quality factor of {q} "
                "and about 0 dB gain at the centre.",
                f"L1 in a {inductance:.6g}\nC1 a out {capacitance:.6g}\nR1 out 0 {res:g}")


FAMILIES = [_divider, _lowpass, _highpass, _inverting, _noninverting, _bandpass]


def generate(per_family=10, seed=11):
    r = random.Random(seed)
    return [make(r, i) for make in FAMILIES for i in range(per_family)]
