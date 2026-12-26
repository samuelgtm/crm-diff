"""Turn a single fictional deal's append-only local source into typed fact revisions."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import handoff
from crm_reconcile.inputs import Reject, digest, key, natural, parse_time, read_json, require, shape

TYPES = dict(owner="seller", reviewer="role", price_minor="minor", seats="quantity",
             quote="revision", policy="revision", unit="unit", options="options",
             schedule="schedule", expiry="instant", sso="boolean", marketing="boolean")


def instant(value):
    parse_time(value)
    require(value.isascii(), "invalid_clock")
    return value


def typed(scope, predicate, value):
    require(predicate in TYPES, "predicate")
    kind = TYPES[predicate]
    if kind == "seller":
        return "seller-" + digest([scope, "seller", key(value)])[:24]
    if kind in ("role", "revision"):
        key(value)
    elif kind in ("minor", "quantity"):
        natural(value, int(kind == "quantity"))
        require(value < (10**14 if kind == "minor" else 10**6), "range")
    elif kind == "unit":
        require(value in ("USD-cent", "EUR-cent", "CAD-cent", "GBP-penny"), "unit")
    elif kind == "boolean":
        require(type(value) is bool, "boolean")
    elif kind == "instant":
        instant(value)
    elif kind in ("options", "schedule"):
        require(type(value) is dict and 1 <= len(value) <= 32, "set")
        for name, row in value.items():
            key(name)
            if kind == "options":
                shape(row, "revision price_minor rival")
                key(row["revision"])
                typed(scope, "price_minor", row["price_minor"])
                require(type(row["rival"]) is bool, "rival")
            else:
                shape(row, "start end")
                require(instant(row["start"]) < instant(row["end"]), "slot")
    return value


def emit(source):
    shape(source, "schema scope deal_id records")
    require(source["schema"] == "fact-source/1", "version")
    scope = digest(["commercial", key(source["scope"])])
    deal = key(source["deal_id"])
    entity = "deal-" + digest([scope, "deal", deal])[:24]
    rows = source["records"]
    require(type(rows) is list and 1 <= len(rows) <= 1000, "records")
    ids = Counter(key(row["id"]) for row in rows)
    issues, revisions = [], []
    for position, row in enumerate(rows, 1):
        shape(row, "id cut_id candidates predicate value valid_from valid_to observed_at supersedes")
        candidates = row["candidates"]
        require(type(candidates) is list and len(candidates) <= 32, "links")
        for token in candidates:
            key(token)
        if ids[row["id"]] != 1 or candidates != [deal]:
            reason = "DUPLICATE_ID" if ids[row["id"]] != 1 else "UNRESOLVED_LINK"
            issues.append(dict(record=position, reason=reason))
            continue
        start, end = instant(row["valid_from"]), row["valid_to"]
        require(end is None or start < instant(end), "interval")
        predicate = key(row["predicate"])
        value = typed(scope, predicate, row["value"])
        pointer = dict(cut_id=key(row["cut_id"]), record=position, sha256=digest(row))
        revisions.append(dict(id=row["id"], entity=entity, scope=scope, predicate=predicate,
                              type=TYPES[predicate], value=value, valid_from=start, valid_to=end,
                              observed_at=instant(row["observed_at"]), supersedes=row["supersedes"],
                              evidence_ref=pointer))
    # A partial history could falsely preserve an approval. Quarantine the batch.
    if issues:
        revisions = []
    latest = {}
    for row in sorted(revisions, key=lambda r: (r["observed_at"], r["id"])):
        parent = latest.get(row["predicate"])
        require(row["supersedes"] == (parent["id"] if parent else None)
                and (not parent or row["observed_at"] > parent["observed_at"]), "lineage")
        latest[row["predicate"]] = row
    result = dict(schema="fact-revisions/1", scope=scope, entity=entity, revisions=revisions,
                  quarantine=issues, state="HOLD" if issues else "REVIEW", authority="none", external_actions=0)
    return dict(result, sha256=digest(result))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--save", type=Path)
    args = parser.parse_args()
    try:
        require(args.source.is_file() and args.source.stat().st_size <= 8_388_608, "source")
        result = emit(read_json(args.source))
        if args.save:
            handoff.save(args.save, result)
        print(json.dumps(result, sort_keys=True))
        return 3 if result["quarantine"] else 0
    except (ValueError, TypeError, OSError, KeyError, RecursionError, OverflowError) as exc:
        reason = exc.code if isinstance(exc, Reject) else "check_source_or_destination"
        print(json.dumps(dict(state="INVALID", reason=reason, authority="none", external_actions=0)))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
