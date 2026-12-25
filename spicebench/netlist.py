"""Turn model output into a safe list of components.

ngspice can run shell commands from a netlist, so model text is never passed through.
Only R, C, L and the provided op-amp are accepted, and each line is rebuilt from parsed parts.
"""
import re

NODE = r"[A-Za-z0-9_+\-]+"  # renamed before simulation, see render
RESERVED = ("in", "out", "0", "gnd")
VALUE = r"\d+(?:\.\d+)?(?:e[+-]?\d+)?(?:meg|[fpnumkg])?(?:ohms?|f|h)?"
PASSIVE = re.compile(rf"^([RCL]\w*)\s+({NODE})\s+({NODE})\s+({VALUE})$", re.I)
OPAMP = re.compile(rf"^(X\w*)\s+({NODE})\s+({NODE})\s+({NODE})\s+opamp$", re.I)
SCALE = {"": 1, "f": 1e-15, "p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3, "k": 1e3, "meg": 1e6, "g": 1e9}


class NetlistError(ValueError):
    pass


def value(text):
    m = re.match(r"^([\d.]+(?:e[+-]?\d+)?)(meg|[fpnumkg])?", text.lower())
    return float(m.group(1)) * SCALE[m.group(2) or ""]


def parse(output):
    output = output.replace("µ", "u").replace("Ω", "").replace("μ", "u")
    blocks = re.findall(r"```[^\n]*\n(.*?)```", output, re.S)
    text = blocks[-1] if blocks else output
    parts = []
    for raw in text.splitlines():
        line = re.split(r"[;$]|//", raw)[0].strip()
        if not line or line[0] in "*.Vv#":
            continue
        m = PASSIVE.match(line) or OPAMP.match(line)
        if m:
            parts.append(m.groups())
        elif blocks:
            raise NetlistError(f"unsupported line: {line[:60]!r}")
    if not parts:
        raise NetlistError("no component lines found")
    if len(parts) > 20:
        raise NetlistError("more than 20 components")
    names = [p[0].upper() for p in parts]
    if len(names) != len(set(names)):
        raise NetlistError("two components share a name")
    return parts


def render(parts):
    """Lines for the simulator. Internal nodes get neutral names, so a node called `v-` is harmless."""
    names = {}

    def node(text):
        key = text.lower()
        return key if key in RESERVED else names.setdefault(key, f"n{len(names) + 1}")

    lines = []
    for p in parts:
        if p[0][0].upper() == "X":
            lines.append(f"{p[0]} {node(p[1])} {node(p[2])} {node(p[3])} opamp")
        else:
            lines.append(f"{p[0]} {node(p[1])} {node(p[2])} {value(p[3]):.9g}")
    return lines
