"""Component tolerance: the fraction of manufactured copies of a design that still meet the spec."""
import random

from .check import simulate
from .netlist import parse, value

TOLERANCE = {"R": 0.01, "C": 0.05, "L": 0.05}


def perturb(parts, rng, tolerance=TOLERANCE):
    """One copy of the circuit with every passive value drawn uniformly within its tolerance."""
    out = []
    for p in parts:
        kind = p[0][0].upper()
        if kind == "X":
            out.append(p)
        else:
            drawn = value(p[3]) * (1 + rng.uniform(-tolerance[kind], tolerance[kind]))
            out.append((p[0], p[1], p[2], f"{drawn:.9e}"))
    return out


def circuit_yield(task, output, samples=100, seed=5):
    """Share of `samples` perturbed copies that still measure to spec. The seed makes the draw repeatable.

    Design rules (part types, minimum resistance) apply to the nominal design, not to the drawn copies.
    """
    parts = parse(output)
    rng = random.Random(f"{seed}:{task.id}")
    return sum(simulate(task, perturb(parts, rng))[0] for _ in range(samples)) / samples
