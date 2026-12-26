"""Reconcile deal-owner and money changes across two reviewed, consecutive CRM cuts."""
import argparse
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import handoff
from crm_reconcile.inputs import (Reject, check_quotes, digest, key, money, natural, parse_time, read_json,
                                  require, shape)

HEADERS = {
    "deal_id": {"deal_id", "Deal ID", "Opportunity ID", "Record ID", "Id"},
    "deal_owner_id": {"deal_owner_id", "Deal owner ID", "Opportunity Owner ID", "OwnerId", "hubspot_owner_id"},
    "amount": {"amount", "Amount"},
    "currency": {"currency", "Currency", "CurrencyIsoCode", "Deal currency code"},
}


def source(path):
    require(path.resolve() == path.absolute() and path.is_file() and path.stat().st_size <= 16_777_216, "source")
    data = path.read_bytes()
    require(0 < len(data) <= 16_777_216 and b"\0" not in data, "source")
    return data, hashlib.sha256(data).hexdigest()


def records(data, scope):
    raw = data.decode("utf-8-sig")
    check_quotes(raw)
    rows = csv.reader(io.StringIO(raw, newline=""), strict=True)
    header = next(rows, [])
    require(0 < len(header) <= 512 and len(set(header)) == len(header), "duplicate_headers")
    index = {}
    for field, aliases in HEADERS.items():
        matches = [i for i, value in enumerate(header) if value in aliases]
        require(len(matches) == 1, "check_commercial_columns")
        index[field] = matches[0]
    result, lines = {}, {}
    for values in rows:
        require(len(values) == len(header) and len(result) < 10000, "check_row")
        row = {k: values[v] for k, v in index.items()}
        ref = "deal-" + digest([scope, "deal", key(row["deal_id"])])[:24]
        owner = "seller-" + digest([scope, "seller", key(row["deal_owner_id"])])[:24]
        require(ref not in result, "duplicate_deal", 4)
        lines[ref] = rows.line_num
        result[ref] = dict(deal_owner=owner, currency=row["currency"], amount_minor=money(row["amount"], row["currency"]))
    require(result, "empty_source", 4)
    return result, lines


def reconcile(folder):
    folder = Path(os.path.abspath(folder))
    meta = folder / "cuts.json"
    _, signature = source(meta)
    control = shape(read_json(meta), "schema scope prior current")
    require(control["schema"] == "commercial-cuts/1", "cuts_version")
    scope = digest(["commercial", key(control["scope"])])
    tables, cuts, positions = [], {}, {}
    for name in ("prior", "current"):
        cut = shape(control[name], "revision at count")
        natural(cut["revision"], 1)
        parse_time(cut["at"])
        data, fingerprint = source(folder / (name + ".csv"))
        table, positions[name] = records(data, scope)
        require(len(table) == natural(cut["count"], 1), "count_mismatch", 4)
        tables.append(table)
        cuts[name] = dict(cut, sha256=fingerprint)
    require(cuts["prior"]["revision"] + 1 == cuts["current"]["revision"]
            and cuts["prior"]["at"] < cuts["current"]["at"], "nonconsecutive_cuts", 4)
    prior, current = tables
    require(prior.keys() == current.keys(), "deal_population_changed", 4)
    events = []
    for ref in sorted(prior):
        if prior[ref] == current[ref]:
            continue
        body = dict(scope=scope, cuts=cuts, reference=ref, before=prior[ref], after=current[ref])
        events.append(dict(**body, event=digest(body)))
    require(source(meta)[1] == signature and all(source(folder / (k + ".csv"))[1] == v["sha256"]
            for k, v in cuts.items()), "source_changed", 4)
    refs = {event["reference"] for event in events}
    locations = {ref: {k: by_ref[ref] for k, by_ref in positions.items()} for ref in sorted(refs)}
    return dict(source_end_lines=locations, schema="commercial-diff/1", scope=scope, cuts=cuts, events=events, authority="none",
                unchanged=len(prior)-len(events), external_actions=0, state="HOLD" if events else "REVIEW")


def confirm(report, reviewed):
    decision = shape(reviewed, "schema event decision reviewed_by reviewed_at")
    require(decision["schema"] == "commercial-review/1" and decision["decision"] == "confirmed",
            "confirm_one_change", 4)
    key(decision["reviewed_by"])
    events = [e for e in report["events"] if e["event"] == decision["event"]]
    require(len(events) == 1 and parse_time(decision["reviewed_at"]) >= parse_time(report["cuts"]["current"]["at"]),
            "stale_review", 4)
    return dict(schema="commercial-event/1", change=events[0], review=decision, authority="none", external_actions=0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--review", type=Path, help="Independent commercial-review/1 file for one exact change.")
    parser.add_argument("--save", type=Path, help="New private JSON file outside this checkout.")
    parser.add_argument("--brief", action="store_true")
    args = parser.parse_args()
    try:
        result = reconcile(args.folder)
        if args.review:
            decision = read_json(args.review)
            result = confirm(result, decision)
            require(read_json(args.review) == decision and confirm(reconcile(args.folder), decision) == result,
                    "changed_review", 4)
        if args.save:
            handoff.save(args.save, result)
        if not args.brief:
            print(json.dumps(result, sort_keys=True))
        elif args.review:
            print("Confirmed event", result["change"]["event"])
            print("Review SHA-256", digest(result["review"]))
            print("Compare the event with the independent approval register before reopening any decision.")
        else:
            print(result["state"], len(result["events"]), "changed,", result["unchanged"], "unchanged")
            for event in result["events"]:
                lines = result["source_end_lines"][event["reference"]]
                print("CSV end lines", lines["prior"], "->", lines["current"], "event", event["event"])
                before, after = event["before"], event["after"]
                if before["deal_owner"] != after["deal_owner"]:
                    print("  Commercial owner changed. Confirm both seller IDs in the original rows.")
                if any(before[k] != after[k] for k in ("currency", "amount_minor")):
                    def value(row):
                        n = row["amount_minor"]
                        return f"{row['currency']} {n//100:,}.{n%100:02d}"
                    print("  Amount", value(before), "->", value(after))
        return 3 if result.get("state") == "HOLD" else 0
    except Reject as exc:
        print(json.dumps(dict(state="UNVERIFIED" if exc.status == 4 else "INVALID", reason=exc.code)))
        return exc.status
    except (OSError, ValueError, KeyError, TypeError, csv.Error, RecursionError, OverflowError):
        print(json.dumps(dict(state="INVALID", reason="check_cuts_and_destinations")))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
