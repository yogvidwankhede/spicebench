"""Write the tasks as JSON lines, one file per split, so they can be used without this code."""
import json
from dataclasses import asdict
from pathlib import Path

from .tasks import dev_set, generate

SPLITS = {"test": generate, "dev": dev_set}


def dumps(tasks):
    return "".join(json.dumps(asdict(t)) + "\n" for t in tasks)


def main():
    Path("data").mkdir(exist_ok=True)
    for split, make in SPLITS.items():
        Path(f"data/{split}.jsonl").write_text(dumps(make()))


if __name__ == "__main__":
    main()
