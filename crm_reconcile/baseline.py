"""Deliberately weak count-and-amount control for the tiny, well-formed example."""

import csv
import json
from collections import Counter
from decimal import Decimal
from pathlib import Path

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "branch-move"


def blind_totals(folder: Path) -> dict:
    counts = {}
    open_cents: Counter[str] = Counter()
    for table in ("accounts", "contacts", "deals"):
        with (folder / f"{table}.csv").open(encoding="utf-8-sig", newline="") as source:
            rows = list(csv.DictReader(source, strict=True))
        counts[table] = len(rows)
        if table == "deals":
            for row in rows:
                if row["stage"] == "open":
                    open_cents[row["currency"]] += int(Decimal(row["amount"]) * 100)
    return {"counts": counts, "open_cents": dict(open_cents)}


def compare_counts(root: Path = EXAMPLE) -> dict:
    before = blind_totals(root / "source")
    after = blind_totals(root / "staged")
    return {"agrees": before == after, "source": before, "staged": after}


if __name__ == "__main__":
    print(json.dumps(compare_counts(), indent=2))
