"""Validate and export the frozen fictional deal-replay/v1 corpus."""

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from crm_reconcile.inputs import Reject, digest, key, natural, parse_time, read_json, require, shape
from deal_cases import ORIGINS, corpus

INPUT_SHA256 = "d4cd1a58cb9221939d333f441b51a795e49485883b416376bb399d429f845da8"
EXPORT_SHA256 = "d99925d01860103f44151b449a5ed728380b5eab43bbbf5033aec4e3d5892e50"

OFFICES = ("East", "Harbor")
ENUMS = {
    "sso": ("SAML", "OIDC"),
    "identity": ("VERIFIED", "SHARED_INBOX", "AMBIGUOUS"),
    "permission": ("GRANTED", "REVOKED"),
    "task": ("FILE", "CHECK", "DONE"),
    "stage": ("OPEN", "COMMIT", "LOST"),
}
BINDINGS = {"pricing": "seats rate", "security": "sso"}
DECISIONS = {
    "pricing": ("KEEP", "REOPEN"),
    "sso": ("KEEP", "REOPEN"),
    "forecast": ("COMMIT", "PIPELINE", "OMIT"),
    "task": ("FILE", "CHECK", "DONE", "REPRICE", "SECURE"),
    "outreach": ("HOLD", "REVIEW"),
}


def clock(value):
    parse_time(value)
    require(value.isascii(), "clock")
    return value


def validate_input(name, valid_at, known_at, events):
    """Validate a complete single input, independent of its serialization order."""
    key(name)
    clock(valid_at)
    clock(known_at)
    require(type(events) is list and 18 <= len(events) <= 64, "events")
    ids, chains = set(), {}
    for row in events:
        shape(row, "id source actor office field value valid_from valid_to "
                   "recorded_at revision replaces")
        identifier = key(row["id"])
        require(identifier.startswith(name + "-") and identifier not in ids, "event_id")
        ids.add(identifier)
        office, field = key(row["office"]), key(row["field"])
        require(office in OFFICES and field in ORIGINS, "scope")
        source, role = ORIGINS[field]
        require(row["source"] == source and row["actor"] == f"{office}-{role}", "origin")
        start, end = clock(row["valid_from"]), row["valid_to"]
        require(end is None or start < clock(end), "interval")
        clock(row["recorded_at"])
        revision = natural(row["revision"], 1)
        chain = chains.setdefault((office, field), {})
        require(revision not in chain, "fork")
        chain[revision] = row
        value = row["value"]
        if field in ENUMS:
            require(value in ENUMS[field], "category")
        elif field in BINDINGS:
            for ref in shape(value, BINDINGS[field]).values():
                natural(ref, 1)
        else:
            require(natural(value, 1) <= 1_000_000, "quantity")

    for office in OFFICES:
        for field in ORIGINS:
            chain = chains.get((office, field), {})
            require(1 in chain and max(chain) == len(chain), "missing_revision")
            root = chain[1]
            require(root["valid_from"] <= valid_at and root["valid_to"] is None
                    and root["recorded_at"] <= known_at and root["replaces"] is None, "root")
            for revision, row in chain.items():
                if revision > 1:
                    parent = chain[revision - 1]
                    require(row["replaces"] == parent["id"]
                            and row["recorded_at"] > parent["recorded_at"], "lineage")
                if field in BINDINGS:
                    for target, version in row["value"].items():
                        bound = chains.get((office, target), {}).get(version)
                        require(bound is not None and bound["recorded_at"] <= row["recorded_at"],
                                "approval_reference")


def labels(values):
    shape(values, " ".join(f"{office}.{key}" for office in OFFICES for key in DECISIONS))
    for column, status in values.items():
        require(status in DECISIONS[column.split(".")[1]], "decision")


def validate_family(family):
    shape(family, "id valid_at known_at events expected variants")
    name, base = family["id"], family["events"]
    cut = (name, family["valid_at"], family["known_at"])
    validate_input(*cut, base)
    before, variants = family["expected"], family["variants"]
    labels(before)
    require(type(variants) is list and len(variants) == 3, "variants")
    changes = set()
    for suffix, variant in zip("abc", variants, strict=True):
        shape(variant, "id event expected required forbidden")
        extra = variant["event"]
        validate_input(*cut, base + [extra])
        require(variant["id"] == extra["id"] == f"{name}-{suffix}", "variant_id")
        changes.add(digest({k: v for k, v in extra.items() if k != "id"}))
        after = variant["expected"]
        labels(after)
        changed = {k for k in before if before[k] != after[k]}
        require(all(k.startswith(extra["office"] + ".") for k in changed), "other_office")
        require(variant["required"] == sorted(changed)
                and variant["forbidden"] == sorted(before.keys() - changed), "partition")
        if (extra["recorded_at"] > family["known_at"] or extra["valid_from"] > family["valid_at"]
                or (extra["valid_to"] is not None and extra["valid_to"] <= family["valid_at"])):
            require(not changed, "outside_cut")
    require(len(changes) == 3, "repeated_edit")


def inputs(data):
    """Return the labelled export's input-only projection for independent pinning."""
    families = []
    for family in data["families"]:
        bare = {k: family[k] for k in ("id", "valid_at", "known_at", "events")}
        bare["variants"] = [dict(id=v["id"], event=v["event"]) for v in family["variants"]]
        families.append(bare)
    return dict(schema=data["schema"], families=families)


def verify(data):
    shape(data, "schema families")
    families = data["families"]
    require(data["schema"] == "deal-replay/v1" and type(families) is list and len(families) == 40,
            "corpus")
    ids = set()
    for family in families:
        validate_family(family)
        ids.add(family["id"])
        ids.update(variant["id"] for variant in family["variants"])
    require(len(ids) == 160, "input_ids")
    require(digest(inputs(data)) == INPUT_SHA256, "input_pin")
    require(digest(data) == EXPORT_SHA256, "export_pin")


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--export", action="store_true", help="write canonical JSON to stdout")
    mode.add_argument("--check", type=Path, help="check an exact local copy of the export")
    args = parser.parse_args()
    try:
        if args.check:
            require(args.check.is_file() and args.check.stat().st_size <= 1_048_576, "file")
        data = read_json(args.check) if args.check else corpus()
        verify(data)
        raw = json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")
        if args.check:
            with args.check.open("rb") as stream:
                require(stream.read(len(raw) + 1) == raw, "noncanonical_file")
        if args.export:
            sys.stdout.buffer.write(raw)
        else:
            summary = dict(schema=data["schema"], families=40, variants=120, inputs=160,
                           input_sha256=INPUT_SHA256, export_sha256=EXPORT_SHA256)
            print(json.dumps(summary, sort_keys=True))
        return 0
    except (ValueError, OSError, RecursionError, OverflowError) as exc:
        reason = exc.code if isinstance(exc, Reject) else "invalid_file"
        print(json.dumps(dict(state="INVALID", reason=reason)), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
