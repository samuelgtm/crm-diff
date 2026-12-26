"""Independent controls for the fictional migration benchmark."""
from collections import Counter
import csv
from decimal import Decimal
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
import scale


def rejected(code, fn, *args):
    try:
        fn(*args)
    except scale.Reject as exc:
        assert exc.code == code
    else:
        raise AssertionError(code)


def check(root):
    result = scale.benchmark(root, 1000, 38)
    assert result["counts"] == dict(raw=1000, distinct=990, duplicate_ids=10, quarantined=20,
                                    admitted=980, closed=30, late=30)
    assert result["held"] == 60 and result["commercial"] == dict(state="HOLD", changed=10)
    with (root / "export.csv").open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    count = Counter(r["deal_id"] for r in rows)
    duplicate = [[i, r["deal_id"]] for i, r in enumerate(rows, 2) if count[r["deal_id"]] != 1]
    assert scale.json.loads((root / "quarantine.json").read_bytes()) == duplicate
    case = scale.Case.load(root)
    for unit in ("USD", "EUR", "CAD"):
        opening = sum(int(Decimal(r["amount"]) * 100) for r in rows
                      if count[r["deal_id"]] == 1 and r["stage"] == "open" and r["currency"] == unit)
        totals = result["totals_cents"][unit]
        assert totals["source"] == opening and totals["raw"] == opening + 370
        assert totals["eligible"] + totals["held"] == totals["raw"]
    assert case.staged.deals["D4"].cents == case.source.deals["D4"].cents + 37
    assert case.staged.deals["D7"].branch_id != case.source.deals["D7"].branch_id
    report = scale.compare(case)
    control = result["totals_cents"]["USD"]["source"] // 31
    report["totals_cents"]["EUR"]["held"] += 1
    rejected("currency_balance", scale.verify, case, report, 10, control)
    report["review"].pop()
    rejected("review_set", scale.verify, case, report, 10, control)
    for name, seed in (("repeat", 38), ("other", 39)):
        dest = root / name
        dest.mkdir()
        scale.generate(dest, 1000, seed)
        assert ((dest / "export.csv").read_bytes() == (root / "export.csv").read_bytes()) == (seed == 38)
        path = dest / "corrections.csv"
        path.write_bytes(path.read_bytes().replace(scale.LATER.encode(), scale.CUT.encode()))
        rejected("correction_lineage", scale.prepare, dest, 1000)
    rejected("row_limit", scale.generate, root, 100001, 38)


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        check(Path(tmp).resolve())
    print("Verified replay, quarantine positions, money, corrections, held links and limits.")
