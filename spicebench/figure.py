"""Draw pass rates from result files as an SVG: grouped bars with 95% Wilson intervals.

python -m spicebench.figure            # rebuild the committed figures listed in FIGURES
python -m spicebench.figure out.svg "Title" "label=results/a.json" "label=results/b.json"
"""
import json
import sys
from pathlib import Path
from xml.sax.saxutils import escape

from .report import passed, wilson

SERIES = (("First try", "#257de0", "feedback", 0),
          ("3 tries, simulator feedback", "#f47230", "feedback", -1),
          ("3 tries, blind retry", "#00b894", "blind_retry", -1))
FIGURES = {
    "figures/test.svg": ("Test split, prompt reasoning-v5", [
        ("Qwen3.5-9B 4-bit", "results/qwen3.5-9b-4bit.json"),
        ("Qwen3.5-0.8B 4-bit", "results/qwen3.5-0.8b-4bit.json"),
        ("Qwen3-0.6B 4-bit", "results/qwen3-0.6b-4bit.json")]),
    "figures/dev.svg": ("Dev split: prompt revisions, Qwen3.5-9B 4-bit", [
        ("v3, 1500 tokens", "results/dev/prompt_v3.json"),
        ("v4, 1500 tokens", "results/dev/prompt_v4.json"),
        ("v5, 2000 tokens", "results/dev/prompt_v5.json")]),
}
LEFT, WIDTH, PLOT, BAR, GAP = 190, 760, 470, 14, 2
GROUP = len(SERIES) * (BAR + GAP) + 18


def bars(result):
    """(passes, tasks) for each series of one result file."""
    return [(passed(result[mode], index), len(result[mode])) for _, _, mode, index in SERIES]


def text(x, y, content, anchor="start", size=12, fill="#666666"):
    return f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{anchor}" font-size="{size}" fill="{fill}">{escape(content)}</text>'


def svg(title, groups):
    """`groups` is a list of (label, result dict)."""
    top = 70
    height = top + GROUP * len(groups) + 30
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height}" '
           f'viewBox="0 0 {WIDTH} {height}" font-family="system-ui, sans-serif" role="img">',
           f"<title>{escape(title)}</title>", f'<rect width="{WIDTH}" height="{height}" fill="#ffffff"/>',
           text(16, 24, title, size=15, fill="#191919")]
    x = 16
    for name, colour, _, _ in SERIES:
        out.append(f'<rect x="{x}" y="38" width="10" height="10" rx="2" fill="{colour}"/>')
        out.append(text(x + 15, 47, name))
        x += 35 + 6.6 * len(name)
    bottom = top + GROUP * len(groups) - 12
    for tick in range(0, 101, 25):
        at = LEFT + PLOT * tick / 100
        out.append(f'<line x1="{at}" y1="{top - 6}" x2="{at}" y2="{bottom}" stroke="#e5e5e5"/>')
        out.append(text(at, bottom + 18, f"{tick}%", "middle", 11))
    for i, (label, result) in enumerate(groups):
        y = top + GROUP * i
        counts = bars(result)
        out.append(text(LEFT - 10, y + 22, label, "end", fill="#191919"))
        out.append(text(LEFT - 10, y + 38, f"{counts[0][1]} tasks", "end", 11))
        for j, ((_, colour, _, _), (k, n)) in enumerate(zip(SERIES, counts)):
            row = y + j * (BAR + GAP)
            low, high = wilson(k, n)
            middle = row + BAR / 2
            if k:
                out.append(f'<rect x="{LEFT}" y="{row}" width="{PLOT * k / n:.1f}" height="{BAR}" fill="{colour}"/>')
            a, b = LEFT + PLOT * low, LEFT + PLOT * high
            out.append(f'<path d="M{a:.1f} {middle}H{b:.1f}M{a:.1f} {middle - 3}v6M{b:.1f} {middle - 3}v6" '
                       'stroke="#191919" stroke-width="1" fill="none"/>')
            out.append(text(b + 6, middle + 4, f"{100 * k / n:.0f}% ({k}/{n})", size=11))
    return "\n".join(out + ["</svg>"]) + "\n"


def main():
    if sys.argv[1:]:
        path, title, *specs = sys.argv[1:]
        wanted = {path: (title, [spec.split("=", 1) for spec in specs])}
    else:
        wanted = FIGURES
    for path, (title, specs) in wanted.items():
        groups = [(label, json.loads(Path(f).read_text())) for label, f in specs]
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(svg(title, groups))


if __name__ == "__main__":
    main()
