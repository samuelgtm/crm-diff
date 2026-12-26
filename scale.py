"""Generate and reconcile a seeded, fictional migration in a new directory."""
import argparse
from collections import Counter
import csv
import json
import os
from pathlib import Path
import platform
import random
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parent))
import commercial
from crm_reconcile.comparison import Case, compare
from crm_reconcile.inputs import TABLES, Reject, money, parse_time, require

SIZES = (1000, 10000, 100000)
UNITS = ("USD", "EUR", "CAD")
CUT = "2027-01-05T00:00:00Z"
LATER = "2027-01-09T00:00:00Z"


def peak_bytes():
    """Process lifetime high water mark. Run one size per interpreter."""
    if sys.platform == "win32":
        import ctypes as ct

        class Counters(ct.Structure):
            _fields_ = [("size", ct.c_ulong), ("faults", ct.c_ulong),
                        ("peak", ct.c_size_t), ("other", ct.c_size_t * 7)]

        counters = Counters()
        if not ct.windll.psapi.GetProcessMemoryInfo(ct.c_void_p(-1), ct.byref(counters), ct.sizeof(counters)):
            raise OSError("Memory measurement unavailable")
        return counters.peak
    import resource
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * (1 if sys.platform == "darwin" else 1024)


def machine():
    return dict(system=platform.system(), architecture=platform.machine(),
                python=platform.python_version(), logical_cpus=os.cpu_count())


def write_csv(path, header, rows):
    with path.open("x", newline="", encoding="utf-8") as out:
        writer = csv.writer(out)
        writer.writerow(header)
        writer.writerows(rows)


def write_json(path, data):
    with path.open("x", encoding="utf-8") as out:
        json.dump(data, out, indent=2)


def amount(cents):
    return f"{cents // 100}.{cents % 100:02}"


def generate(root, size, seed):
    require(size in SIZES, "row_limit")
    rng = random.Random(seed)
    rows, corrections = [], []
    control = 0
    for block in range(size // 100):
        base = rng.randrange(100, 1000000)
        control += base
        for j in range(99):
            price = base + (j % 3) * 100
            key = f"D{block * 100 + j}"
            branch = "A" if j < 90 else "B"
            row = [key, branch, "C" + branch, amount(price), UNITS[j % 3],
                   "won" if 1 <= j <= 3 else "open", "2027-01-01"]
            rows.append(row)
            if j == 0:
                rows.append(row.copy())
            if 4 <= j <= 6:
                corrections.append([key, amount(price + 37), CUT, LATER])
    rng.shuffle(rows)
    write_csv(root / "export.csv", TABLES["deals"], rows)
    write_csv(root / "corrections.csv", ["deal_id", "amount", "effective_at", "observed_at"], corrections)
    return control


def read_rows(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def snapshot(root, side, rows):
    folder = root / side
    folder.mkdir()
    write_csv(folder / "accounts.csv", TABLES["accounts"],
              [(b, "P", "Fictional " + b, "demo.invalid", "owner-" + b, "00000") for b in "AB"])
    write_csv(folder / "contacts.csv", TABLES["contacts"], [("CA", "A"), ("CB", "B")])
    write_csv(folder / "deals.csv", TABLES["deals"], ([r[k] for k in TABLES["deals"]] for r in rows))
    write_json(folder / "manifest.json", dict(schema="snapshot/1", workspace="fictional", source=side,
               scope="migration", batch=side + "-1", cutoff=CUT, timezone="UTC", currency_scale=2,
               population="full", pages=dict(expected=1, received=1, complete=True), mapping_revision=1,
               counts=dict(accounts=2, contacts=2, deals=len(rows))))


def prepare(root, size):
    rows = read_rows(root / "export.csv")
    counts = Counter(r["deal_id"] for r in rows)
    require(len(rows) == size and sum(r["branch_id"] == "A" for r in rows) == size * 91 // 100,
            "raw_population")
    # Quarantine every occurrence, retaining one-based CSV positions including header.
    excluded = [[i, r["deal_id"]] for i, r in enumerate(rows, 2) if counts[r["deal_id"]] > 1]
    blocks = size // 100
    require(Counter(key for _, key in excluded) == {f"D{100*i}": 2 for i in range(blocks)}, "duplicates")
    write_json(root / "quarantine.json", excluded)
    clean = {r["deal_id"]: r for r in rows if counts[r["deal_id"]] == 1}
    require({k for k, r in clean.items() if r["stage"] != "open"} ==
            {f"D{100*i+j}" for i in range(blocks) for j in (1, 2, 3)}, "closed")
    snapshot(root, "source", clean.values())
    revised = set()
    for event in read_rows(root / "corrections.csv"):
        key = event["deal_id"]
        require(key in clean and key not in revised and parse_time(event["effective_at"]) <= parse_time(CUT)
                < parse_time(event["observed_at"]) <= parse_time(LATER), "correction_lineage")
        revised.add(key)
        row = clean[key]
        require(money(event["amount"], row["currency"]) == money(row["amount"], row["currency"]) + 37,
                "correction_value")
        row["amount"] = event["amount"]
    require(revised == {f"D{100*i+j}" for i in range(blocks) for j in (4, 5, 6)}, "correction_set")
    for i in range(blocks):
        for j in (7, 8, 9):
            clean[f"D{100*i+j}"]["branch_id"] = "B"
    snapshot(root, "staged", clean.values())
    write_json(root / "crosswalk.json", dict(schema="branch-map/1", workspace="fictional",
               source="source", target="staged", revision=1,
               mappings=[dict(external_id=b, branch_id=b, approved=True,
                              valid_from="2027-01-01T00:00:00Z", valid_until="2028-01-01T00:00:00Z")
                         for b in "AB"]))
    return dict(raw=len(rows), distinct=len(counts), duplicate_ids=len(set(k for _, k in excluded)),
                quarantined=len(excluded), admitted=len(clean), late=len(revised),
                closed=sum(r["stage"] != "open" for r in clean.values()))


def verify(case, result, blocks, control):
    # Independent arithmetic per block. IDs 4..98 contribute 31, 32, 32 open
    # deals. One price correction and one wrong branch are held in each unit.
    require(result["status"] == "REVIEW" and not result["blind_pass"] and not result["population_issues"]
            and len(result["links"]) == 98 * blocks and set(result["totals_cents"]) == set(UNITS),
            "comparison")
    expected = {case.reference("deal", f"D{100*i+j}"): "DEAL_CHANGED" if j < 7 else "BRANCH_MISMATCH"
                for i in range(blocks) for j in range(4, 10)}
    require(len(result["review"]) == len(expected) and
            {r["deal"]: r["reason"] for r in result["review"]} == expected, "review_set")
    totals = {}
    for unit, count, offset in (("USD", 31, 0), ("EUR", 32, 100), ("CAD", 32, 200)):
        value = control + offset * blocks
        expected = dict(source=count * value, raw=count * value + 37 * blocks,
                        held=2 * value + 37 * blocks, eligible=(count - 2) * value,
                        residual=0, unexplained_missing=0)
        actual = result["totals_cents"][unit]
        require(all(actual[key] == value for key, value in expected.items()), "currency_balance")
        totals[unit] = {key: actual[key] for key in expected}
    return totals


def commercial_probe(root, size):
    """Exercise the separate owner-change route on two complete, unique cuts."""
    write_json(root / "cuts.json", dict(schema="commercial-cuts/1", scope="fictional",
               prior=dict(revision=1, at=CUT, count=size), current=dict(revision=2, at=LATER, count=size)))
    for side in ("prior", "current"):
        write_csv(root / (side + ".csv"), commercial.HEADERS,
                  ((f"D{i}", "B" if side == "current" and i % 100 == 0 else "A",
                    "10.00", UNITS[i % 3]) for i in range(size)))
    try:
        report = commercial.reconcile(root)
    except Reject as error:
        if size == 100000 and error.code == "check_row":
            return dict(state="INVALID", reason=error.code, limit=10000)
        raise
    require(size <= 10000 and report["state"] == "HOLD" and len(report["events"]) == size // 100
            and report["unchanged"] == size - size // 100, "commercial_control")
    return dict(state=report["state"], changed=len(report["events"]))


def benchmark(root, size, seed):
    start = perf_counter()
    control = generate(root, size, seed)
    generated = perf_counter()
    counts = prepare(root, size)
    prepared = perf_counter()
    case = Case.load(root)
    loaded = perf_counter()
    result = compare(case)
    compared = perf_counter()
    totals = verify(case, result, size // 100, control)
    verified = perf_counter()
    probe = commercial_probe(root, size)
    return dict(schema="migration-scale/1", seed=seed, counts=counts, state=result["status"],
                held=len(result["review"]), snapshot=case.signature, totals_cents=totals,
                cut=CUT, observed_through=LATER, machine=machine(), commercial=probe,
                authority="none", external_actions=0,
                seconds=dict(generate=generated-start, prepare=prepared-generated, load=loaded-prepared,
                             compare=compared-loaded, migration=verified-start, commercial=perf_counter()-verified,
                             total=perf_counter()-start), peak_bytes=peak_bytes())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size", type=int, choices=SIZES, default=1000)
    parser.add_argument("--seed", type=int, default=38)
    parser.add_argument("--out", type=Path, help="Keep the fictional exports in a new directory")
    args = parser.parse_args()
    try:
        if args.out:
            args.out.mkdir()
            report = benchmark(args.out, args.size, args.seed)
            write_json(args.out / "report.json", report)
        else:
            with TemporaryDirectory() as tmp:
                report = benchmark(Path(tmp), args.size, args.seed)
    except (ValueError, KeyError, OSError, MemoryError) as error:
        print(json.dumps(dict(state="UNVERIFIED", reason=error.code if isinstance(error, Reject)
                              else type(error).__name__, external_actions=0)))
        return 2
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
