"""Run an AC sweep in ngspice and return the transfer function from `in` to `out`."""
import subprocess
import tempfile
from pathlib import Path

from .netlist import NetlistError, render

DECK = """spicebench
.subckt opamp inp inn out
E1 out 0 inp inn 1e6
.ends
V1 in 0 AC 1
{parts}
{load}
.control
set numdgt=12
ac dec 500 1 10meg
wrdata ac.dat v(out) i(v1)
quit
.endc
.end
"""


def sweep(parts, load=0.0):
    with tempfile.TemporaryDirectory() as tmp:
        Path(tmp, "deck.cir").write_text(DECK.format(parts="\n".join(render(parts)),
                                                    # "#" cannot appear in a parsed name, so the load never clashes
                                                    load=f"R#load out 0 {load:.9g}" if load else ""))
        try:
            run = subprocess.run(["ngspice", "-b", "deck.cir"], cwd=tmp, capture_output=True, text=True, timeout=20)
        except subprocess.TimeoutExpired:
            raise NetlistError("simulation timed out") from None
        data = Path(tmp, "ac.dat")
        if not data.exists():
            reason = next((s for s in (run.stdout + run.stderr).splitlines() if "rror" in s or "ingular" in s), "")
            raise NetlistError(f"simulation failed (check every node has a path to ground) {reason[:100]}".strip())
        rows = []
        for line in data.read_text().splitlines():
            f, re_v, im_v, _, re_i, im_i = map(float, line.split())
            rows.append((f, complex(re_v, im_v), complex(re_i, im_i)))
    if not rows:
        raise NetlistError("simulation produced no data")
    return rows
