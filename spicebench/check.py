"""Compare the simulated circuit with the task's specification. Returns (passed, message)."""
from .netlist import NetlistError, parse, value
from .simulate import sweep

HALF_POWER = 2 ** -0.5


def _at(rows, f):
    return min(rows, key=lambda row: abs(row[0] - f))


def _near(measured, target, tolerance):
    return abs(measured - target) <= tolerance * abs(target)


def measure(kind, target, rows):
    mags = [abs(v) for _, v, _ in rows]
    if kind == "divider":
        gain = abs(rows[0][1])
        current = abs(rows[0][2])
        resistance = 1 / current if current else float("inf")
        ok = _near(gain, target["ratio"], 0.02) and 999 <= resistance <= 100_100
        return ok, f"output ratio {gain:.3f} (want {target['ratio']}), source sees {resistance:.0f} ohm"
    if kind in ("lowpass", "highpass"):
        ordered = rows if kind == "lowpass" else rows[::-1]
        passband = abs(ordered[0][1])
        if not 0.9 <= passband <= 1.1:
            return False, f"passband gain is {passband:.3f}, want about 1"
        cutoff = next((f for f, v, _ in ordered if abs(v) <= passband * HALF_POWER), None)
        if cutoff is None:
            return False, "response never drops by 3 dB"
        stop = abs(_at(rows, target["f"] * (10 if kind == "lowpass" else 0.1))[1])
        ok = _near(cutoff, target["f"], 0.1) and stop <= 0.15
        return ok, f"cutoff {cutoff:.0f} Hz (want {target['f']}), stopband gain {stop:.3f}"
    if kind in ("inverting", "noninverting"):
        v = _at(rows, 1000)[1]
        want = -target["gain"] if kind == "inverting" else target["gain"]
        return _near(v.real, want, 0.02) and abs(v.imag) < 0.05 * abs(want), f"gain at 1 kHz {v.real:.2f} (want {want})"
    if kind == "bandpass":
        peak = max(range(len(rows)), key=mags.__getitem__)
        height, f0 = mags[peak], rows[peak][0]
        low = next((rows[i][0] for i in range(peak, -1, -1) if mags[i] <= height * HALF_POWER), None)
        high = next((rows[i][0] for i in range(peak, len(rows)) if mags[i] <= height * HALF_POWER), None)
        if low is None or high is None:
            return False, f"peak gain {height:.2f} at {f0:.0f} Hz but the response is not band-pass"
        q = f0 / (high - low)
        ok = _near(f0, target["f"], 0.1) and _near(q, target["q"], 0.25) and 0.7 <= height <= 1.2
        return ok, f"centre {f0:.0f} Hz (want {target['f']}), Q {q:.1f} (want {target['q']}), peak gain {height:.2f}"
    raise ValueError(kind)


def check(task, output):
    try:
        parts = parse(output)
        if task.kind in ("inverting", "noninverting"):
            if sum(p[0][0].upper() == "X" for p in parts) != 1:
                return False, "use exactly one op-amp"
            if any(p[0][0].upper() == "R" and value(p[3]) < 999 for p in parts):
                return False, "every resistor must be at least 1k ohm"
        elif any(p[0][0].upper() == "X" for p in parts):
            return False, "this circuit must be passive, no op-amp"
        return measure(task.kind, task.target, sweep(parts))
    except NetlistError as e:
        return False, str(e)
