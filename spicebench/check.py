"""Compare the simulated circuit with the task's specification. Returns (passed, message)."""
import math

from .netlist import NetlistError, parse, value
from .simulate import sweep

HALF_POWER = 2 ** -0.5
# Allowed number of op-amps per kind, as (fewest, most). Kinds not listed are passive.
OPAMPS = {"inverting": (1, 1), "noninverting": (1, 1), "active_lowpass": (1, 1), "butterworth": (0, 1)}
MIN_RESISTOR = ("inverting", "noninverting", "active_lowpass", "butterworth")
RESISTIVE = ("divider", "loaded_divider")


def _at(rows, f):
    return min(rows, key=lambda row: abs(row[0] - f))


def _near(measured, target, tolerance):
    return abs(measured - target) <= tolerance * abs(target)


def _crossing(freqs, mags, level, start, step):
    """Frequency where the response first crosses `level`, walking from `start`; None if it never does.

    Interpolated on a log-frequency axis, so the result is not quantised to the sweep points.
    """
    above = mags[start] > level
    i = start + step
    while 0 <= i < len(mags):
        if (mags[i] > level) != above:
            fraction = (level - mags[i - step]) / (mags[i] - mags[i - step])
            return math.exp(math.log(freqs[i - step]) + fraction * math.log(freqs[i] / freqs[i - step]))
        i += step
    return None


def measure(kind, target, rows):
    freqs = [f for f, _, _ in rows]
    mags = [abs(v) for _, v, _ in rows]
    if kind in RESISTIVE:
        gain = mags[0]
        current = abs(rows[0][2])
        resistance = 1 / current if current else float("inf")
        ok = _near(gain, target["ratio"], 0.02) and 999 <= resistance <= 100_100
        return ok, f"output ratio {gain:.3f} (want {target['ratio']}), source sees {resistance:.0f} ohm"
    if kind in ("lowpass", "highpass", "butterworth", "active_lowpass"):
        last = len(mags) - 1
        start, step = (last, -1) if kind == "highpass" else (0, 1)
        passband = mags[start]
        if kind == "active_lowpass":
            v = rows[0][1]
            if not _near(v.real, -target["gain"], 0.02):
                return False, f"low-frequency gain {v.real:.2f} (want -{target['gain']})"
        elif not 0.9 <= passband <= 1.1:
            return False, f"passband gain is {passband:.3f}, want about 1"
        cutoff = _crossing(freqs, mags, passband * HALF_POWER, start, step)
        if cutoff is None:
            return False, "response never drops by 3 dB"
        stop = abs(_at(rows, target["f"] * (0.1 if kind == "highpass" else 10))[1]) / passband
        if kind == "butterworth":
            peak = max(mags) / passband
            ok = _near(cutoff, target["f"], 0.05) and stop <= 0.015 and peak <= 1.02
            return ok, (f"cutoff {cutoff:.0f} Hz (want {target['f']}), gain at 10x cutoff {stop:.4f} "
                        f"(want <= 0.015), peak {peak:.3f} (want <= 1.02)")
        ok = _near(cutoff, target["f"], 0.1) and stop <= 0.15
        return ok, f"cutoff {cutoff:.0f} Hz (want {target['f']}), stopband gain {stop:.3f} of passband"
    if kind in ("inverting", "noninverting"):
        v = _at(rows, 1000)[1]
        want = -target["gain"] if kind == "inverting" else target["gain"]
        return _near(v.real, want, 0.02) and abs(v.imag) < 0.05 * abs(want), f"gain at 1 kHz {v.real:.2f} (want {want})"
    if kind in ("bandpass", "notch"):
        notch = kind == "notch"
        centre = (min if notch else max)(range(len(rows)), key=mags.__getitem__)
        height, f0 = mags[centre], freqs[centre]
        passband = min(mags[0], mags[-1])
        if notch and not (0.9 <= mags[0] <= 1.1 and 0.9 <= mags[-1] <= 1.1):
            return False, f"gain far from the centre is {mags[0]:.2f} and {mags[-1]:.2f}, want about 1"
        level = (passband if notch else height) * HALF_POWER
        if notch and height >= level:
            return False, f"no notch: the lowest gain is {height:.2f}"
        low = _crossing(freqs, mags, level, centre, -1)
        high = _crossing(freqs, mags, level, centre, 1)
        if low is None or high is None:
            return False, f"gain {height:.2f} at {f0:.0f} Hz but the response is not {'band-stop' if notch else 'band-pass'}"
        q = f0 / (high - low)
        ok = _near(f0, target["f"], 0.1) and _near(q, target["q"], 0.25)
        ok = ok and (height <= 0.2 if notch else 0.7 <= height <= 1.2)
        return ok, (f"centre {f0:.0f} Hz (want {target['f']}), Q {q:.1f} (want {target['q']}), "
                    f"{'centre' if notch else 'peak'} gain {height:.2f}")
    raise ValueError(kind)


def check_parts(task, parts):
    opamps = sum(p[0][0].upper() == "X" for p in parts)
    fewest, most = OPAMPS.get(task.kind, (0, 0))
    if not fewest <= opamps <= most:
        if most == 0:
            return False, "this circuit must be passive, no op-amp"
        return False, "use exactly one op-amp" if fewest else "use at most one op-amp"
    if task.kind in RESISTIVE and any(p[0][0].upper() != "R" for p in parts):
        return False, "a resistive divider may only use resistors"
    if task.kind in MIN_RESISTOR and any(p[0][0].upper() == "R" and value(p[3]) < 999 for p in parts):
        return False, "every resistor must be at least 1k ohm"
    return simulate(task, parts)


def simulate(task, parts):
    """Measured spec only, without the design rules above."""
    try:
        return measure(task.kind, task.target, sweep(parts, task.load))
    except NetlistError as e:
        return False, str(e)


def check(task, output):
    try:
        parts = parse(output)
    except NetlistError as e:
        return False, str(e)
    return check_parts(task, parts)
