"""Compare three fictional, paginated deal exports against a retained coverage control."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sys
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
from crm_reconcile.inputs import (CURRENCIES, Reject, digest, key, money, natural, parse_time,
                                  read_json, require, shape)

# Closed, flat projections. The exporter supplies both clocks, including for tombstones.
PROFILES = {
    "salesforce": dict(version="salesforce-opportunity/1", unit="decimal", fields=dict(
        deal="Id", seller="OwnerId", amount="Amount", currency="CurrencyIsoCode",
        deleted="IsDeleted", effective_at="EffectiveAt__c", observed_at="ObservedAt__c")),
    "hubspot": dict(version="hubspot-deal/1", unit="decimal", fields=dict(
        deal="hs_object_id", seller="hubspot_owner_id", amount="amount", currency="deal_currency_code",
        deleted="archived", effective_at="effective_at", observed_at="observed_at")),
    "warehouse": dict(version="warehouse-deal/1", unit="minor", fields=dict(
        deal="deal_key", seller="seller_key", amount="amount_minor", currency="currency",
        deleted="is_deleted", effective_at="effective_at", observed_at="observed_at")),
}
CRM_PROFILES = {
    "salesforce": PROFILES["salesforce"],
    "hubspot": PROFILES["hubspot"],
    "zoho": dict(version="zoho-deal/1", unit="decimal", fields=dict(
        deal="id", seller="Owner_Id", amount="Amount", currency="Currency",
        deleted="Deleted", effective_at="Effective_At", observed_at="Observed_At")),
}


class Mode(NamedTuple):
    profiles: dict
    control_schema: str
    report_schema: str


MODES = {
    "warehouse": Mode(PROFILES, "deal-coverage/1", "deal-reconciliation/1"),
    "three-crm": Mode(CRM_PROFILES, "deal-coverage/2", "deal-reconciliation/2"),
}
CUT = "scope cut_id as_of known_at population"
MAX_ROWS = 10_000
MAX_PAGES = 1_000


def utc(value):
    require(isinstance(value, str) and value.isascii(), "invalid_clock")
    parse_time(value)
    return value


def instant(value):
    require(isinstance(value, str) and value.isascii() and re.fullmatch(
        r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(Z|[+-](?:(?:0\d|1[0-3]):[0-5]\d|14:00))", value)
        and not value.endswith("-00:00"), "invalid_clock")
    try:
        return datetime.fromisoformat(value).astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    except (ValueError, OverflowError):
        raise Reject("invalid_clock") from None


def fingerprint(value):
    require(isinstance(value, str) and re.fullmatch("[a-f0-9]{64}", value), "invalid_sha256")
    return value


def links(rows, kind, scope, profiles=PROFILES):
    require(type(rows) is list and 1 <= len(rows) <= MAX_ROWS, "roster_size")
    maps = {name: {} for name in profiles}
    fields = "id " + " ".join(profiles) + (" deleted" if kind == "deal" else "")
    roster = {}
    for row in rows:
        shape(row, fields)
        ref = kind + "-" + digest([scope, kind, key(row["id"])])[:24]
        require(ref not in roster, "duplicate_canonical_id", 4)
        if kind == "deal":
            require(type(row["deleted"]) is bool, "invalid_deletion")
        roster[ref] = row.get("deleted")
        for name, mapping in maps.items():
            native = key(row[name])
            require(native not in mapping, "ambiguous_link", 4)
            mapping[native] = ref
    return maps, roster


def canonical(raw, profile, deals, sellers, cut):
    fields = profile["fields"]
    shape(raw, " ".join(fields.values()))
    row = {field: raw[column] for field, column in fields.items()}
    deal = deals.get(key(row["deal"]))
    require(deal is not None, "unknown_deal", 4)
    effective, observed = instant(row["effective_at"]), instant(row["observed_at"])
    require(effective <= cut["as_of"] and effective <= observed <= cut["known_at"], "outside_cut", 4)
    require(type(row["deleted"]) is bool, "invalid_deletion")
    fact = dict(deleted=row["deleted"], effective_at=effective, observed_at=observed)
    if row["deleted"]:
        require(all(row[k] is None for k in ("seller", "currency", "amount")), "tombstone_payload", 4)
    else:
        seller = sellers.get(key(row["seller"]))
        require(seller is not None, "unknown_seller", 4)
        currency, amount = row["currency"], row["amount"]
        require(type(currency) is str and currency in CURRENCIES, "unsupported_currency")
        if profile["unit"] == "decimal":
            require(type(amount) is str, "invalid_amount")
            minor = money(amount, currency)
        else:
            minor = natural(amount)
            require(minor < 10**14, "invalid_amount")
        fact.update(deal_owner=seller, currency=currency, amount_minor=minor)
    return deal, fact


def snapshot(doc, profile, expected, cut, deals, sellers, roster):
    shape(doc, "schema profile batch pages " + CUT)
    require(doc["schema"] == "deal-export/1" and doc["profile"] == profile["version"], "profile")
    shape(expected, "batch mapping_sha256 page_sha256")
    require(fingerprint(expected["mapping_sha256"]) == digest(profile), "mapping_changed", 4)
    require(key(doc["batch"]) == key(expected["batch"]) and
            all(doc[field] == cut[field] for field in CUT.split()), "cut_mismatch", 4)
    pages, hashes = doc["pages"], expected["page_sha256"]
    require(type(hashes) is list and 1 <= len(hashes) <= MAX_PAGES, "page_control")
    require(type(pages) is list, "invalid_pages")
    require(len(pages) == len(hashes), "incomplete_pages", 4)
    facts, positions = {}, {}
    cursor, seen = None, set()
    for number, page in enumerate(pages, 1):
        shape(page, "number cursor next rows")
        require(natural(page["number"], 1) == number and page["cursor"] == cursor, "page_sequence", 4)
        cursor = page["next"]
        require((cursor is None) == (number == len(pages)), "cursor_boundary", 4)
        if cursor is not None:
            require(key(cursor) not in seen, "cursor_cycle", 4)
            seen.add(cursor)
        rows = page["rows"]
        require(type(rows) is list, "invalid_rows")
        require(0 < len(rows) <= MAX_ROWS - len(facts), "page_size", 4)
        for position, raw in enumerate(rows, 1):
            ref, fact = canonical(raw, profile, deals, sellers, cut)
            require(ref not in facts, "duplicate_deal", 4)
            require(fact["deleted"] == roster[ref], "deletion_mismatch", 4)
            facts[ref] = fact
            positions[ref] = dict(page=number, row=position, sha256=digest(raw))
        require(digest(page) == fingerprint(hashes[number - 1]), "page_changed", 4)
    require(facts.keys() == roster.keys(), "incomplete_roster", 4)
    evidence = dict(profile=profile["version"], mapping_sha256=digest(profile),
                    source_sha256=digest(doc), page_sha256=hashes, positions=positions,
                    population_sha256=digest(facts))
    return facts, evidence


def reconcile(control, sources, expect, *, mode="warehouse", expect_population=None):
    require(mode in MODES, "invalid_mode")
    profiles, control_schema, report_schema = MODES[mode]
    if expect_population is not None:
        fingerprint(expect_population)
    require(digest(control) == fingerprint(expect), "control_changed", 4)
    shape(control, "schema deals sellers sources " + CUT)
    require(control["schema"] == control_schema, "control_version")
    require(control["population"] == "full", "partial_population", 4)
    require(utc(control["as_of"]) <= utc(control["known_at"]), "invalid_cut")
    key(control["cut_id"])
    scope = digest(["commercial", key(control["scope"])])
    deals, roster = links(control["deals"], "deal", scope, profiles)
    sellers, _ = links(control["sellers"], "seller", scope, profiles)
    shape(control["sources"], " ".join(profiles))
    require(set(sources) == set(profiles), "incomplete_sources", 4)
    population, evidence = None, {}
    for name, profile in profiles.items():
        facts, evidence[name] = snapshot(sources[name], profile, control["sources"][name], control,
                                         deals[name], sellers[name], roster)
        if population is None:
            population = facts
        require(facts == population, "population_mismatch", 4)
    population_sha256 = digest(population)
    if expect_population is not None:
        require(population_sha256 == expect_population, "population_changed", 4)
    deleted = sum(roster.values())
    result = dict(schema=report_schema, state="REVIEW", certified=True, authority="none",
                  external_actions=0, control_sha256=expect, scope=scope, as_of=control["as_of"],
                  known_at=control["known_at"], active=len(roster) - deleted, deleted=deleted,
                  population=population, population_sha256=population_sha256, evidence=evidence)
    return dict(result, sha256=digest(result))


def load(path):
    path = Path(os.path.abspath(path))
    require(path.resolve() == path, "linked_input")
    require(path.is_file(), "missing_input", 4)
    require(path.stat().st_size <= 8_388_608, "input_size")
    return read_json(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--mode", choices=MODES, default="warehouse",
                        help="Compare Salesforce and HubSpot with the warehouse (default) or Zoho (three-crm).")
    parser.add_argument("--control", required=True, type=Path)
    parser.add_argument("--expect", required=True, help="Independently retained coverage JSON digest.")
    parser.add_argument("--expect-population", metavar="SHA256",
                        help="Independently retained canonical population digest for this scope and cut.")
    args = parser.parse_args()
    mode = MODES[args.mode]
    try:
        control = load(args.control)
        docs = {name: load(args.folder / (name + ".json")) for name in mode.profiles}
        report = reconcile(control, docs, args.expect, mode=args.mode,
                           expect_population=args.expect_population)
        print(json.dumps(report, sort_keys=True, allow_nan=False))
        return 0
    except (ValueError, OSError, RuntimeError, OverflowError) as exc:
        status = exc.status if isinstance(exc, Reject) else 2
        reason = exc.code if isinstance(exc, Reject) else "check_inputs"
        print(json.dumps(dict(schema=mode.report_schema, certified=False, authority="none",
                              external_actions=0, state="UNVERIFIED" if status == 4 else "INVALID",
                              reason=reason)))
        return status


if __name__ == "__main__":
    raise SystemExit(main())
