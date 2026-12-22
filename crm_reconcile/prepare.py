"""Map two CRM export sets into a fresh private comparison. No network or CRM writes."""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .comparison import Case, compare
from .inputs import (
    TABLES, Manifest, Reject, _text, business_date, check_quotes, digest, key,
    money, natural, normalize, parse_time, read_json, require, shape,
)

SIDES = ("source", "staged")
PRIMARY = {"accounts": "branch_id", "contacts": "contact_id", "deals": "deal_id"}
# The deal, account, owner, stage and amount fields follow the Graph CRM profiles.
# A primary contact, parent relationship and opening time are additionally required.
PROFILES = {
    "record-labels": {
        "accounts": ["Record ID", "Parent Company ID", "Company name", "Company domain name",
                     "Company owner ID", "Postal code"],
        "contacts": ["Record ID", "Associated Company IDs"],
        "deals": ["Record ID", "Associated Company IDs", "Associated Contact IDs", "Amount",
                  "Currency", "Deal stage", "Create date"],
    },
    "object-fields": {
        "accounts": ["Id", "ParentId", "Name", "Website", "OwnerId", "BillingPostalCode"],
        "contacts": ["Id", "AccountId"],
        "deals": ["Id", "AccountId", "PrimaryContactId", "Amount", "CurrencyIsoCode",
                  "StageName", "CreatedDate"],
    },
    "canonical": TABLES,
}
STAGES = {"open": "open", "won": "won", "lost": "lost", "Discovery": "open",
          "Proposal": "open", "Proposal sent": "open", "Negotiation": "open",
          "Closed Won": "won", "Closed Lost": "lost", "closedwon": "won",
          "closedlost": "lost", "contractsent": "open"}
REPAIR = {
    "missing_header": "Edit the column map to match this export.",
    "unknown_stage": "Confirm the business meaning and add this value to the stage map.",
    "ambiguous_association": "Supply the approved primary association from the steward.",
    "invalid_amount": "Check the decimal and grouping marks. Keep at most two fractional digits.",
    "unsupported_currency": "Check the ISO currency and minor units. Never infer an exchange rate.",
    "invalid_business_date": "Supply ISO dates or timestamps with a confirmed offset and check the cutoff.",
    "missing_offset": "Use an offset on each timestamp or confirm a fixed source offset in the map.",
    "missing_branch": "Re-export the complete relationship tables for this cutoff.",
    "missing_contact": "Confirm the primary contact exists in the same export.",
    "population_mismatch": "Request a full export and a separate steward roster for the same cutoff.",
    "incomplete_pages": "Collect every page before comparing.",
    "duplicate_identity": "Resolve aliases and duplicate external keys at the source.",
    "unconfirmed_map": "Confirm columns, stage meanings, amount format and time handling first.",
}


def profile(name: str) -> dict[str, Any]:
    return dict(columns={t: dict(zip(fields, PROFILES[name][t], strict=True))
                         for t, fields in TABLES.items()}, stages=STAGES.copy(),
                decimal=".", grouping=",", utc_offset=None)


def template(left: str, right: str) -> dict[str, Any]:
    return {"schema": "export-map/1", "revision": 1, "confirmed": False,
            "source": profile(left), "staged": profile(right)}


def apply_graph_profile(rule: dict, path: Path) -> None:
    """Reuse reviewed deal columns and stage meanings. Alias admission stays with the steward."""
    data = read_json(path)
    require(data.get("version") == "mg.crm-import/1", "graph_profile")
    cols = shape(data["columns"], "deal account owner stage amount currency close")
    for here, there in (("deal_id", "deal"), ("branch_id", "account"), ("stage", "stage"),
                        ("amount", "amount"), ("currency", "currency")):
        rule["columns"]["deals"][here] = cols[there]
    rule["stages"] = data["status"]


def validate_map(config: dict[str, Any]) -> None:
    shape(config, "schema revision confirmed source staged")
    require(config["schema"] == "export-map/1" and config["confirmed"] is True, "unconfirmed_map")
    natural(config["revision"], 1)
    for side in SIDES:
        rule = shape(config[side], "columns stages decimal grouping utc_offset")
        shape(rule["columns"], "accounts contacts deals")
        for t, fields in TABLES.items():
            columns = shape(rule["columns"][t], " ".join(fields))
            require(all(isinstance(x, str) and normalize(x) for x in columns.values())
                    and len({normalize(x) for x in columns.values()}) == len(fields), "shared_column")
        stages = rule["stages"]
        require(type(stages) is dict and bool(stages)
                and len({normalize(k) for k in stages}) == len(stages)
                and all(normalize(k) and s in ("open", "lost", "won") for k, s in stages.items()),
                "invalid_stage_map")
        require(rule["decimal"] in (".", ",") and rule["grouping"] in ("", ".", ",", " ")
                and rule["decimal"] != rule["grouping"], "invalid_number_format")
        offset = rule["utc_offset"]
        require(offset is None or type(offset) is int and -720 <= offset <= 840, "invalid_offset")


def amount(raw: str, rule: dict[str, Any], currency: str) -> str:
    grouping, decimal = rule["grouping"], rule["decimal"]
    whole, _, fraction = raw.partition(decimal)
    if grouping and grouping in whole:
        require(re.fullmatch(r"[0-9]{1,3}(?:" + re.escape(grouping) + r"[0-9]{3})+", whole) is not None,
                "invalid_amount")
        whole = whole.replace(grouping, "")
    if decimal in raw:
        require(re.fullmatch("[0-9]{1,2}", fraction) is not None, "invalid_amount")
    require(whole.isascii() and whole.isdigit(), "invalid_amount")
    cents = money(whole + ("." + fraction if fraction else ""), currency)
    return f"{cents // 100}.{cents % 100:02d}"


def opened(raw: str, cutoff: str, offset: int | None) -> str:
    if len(raw) == 10:
        return business_date(raw, cutoff)
    try:
        require(bool(re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}[T ][0-9]{2}:[0-9]{2}"
                                  r"(?::[0-9]{2}(?:\.[0-9]{1,6})?)?(?:Z|[+-][0-9]{2}:[0-9]{2})?", raw)),
                "invalid_business_date")
        when = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if when.tzinfo is None:
            require(offset is not None, "missing_offset")
            when = when.replace(tzinfo=timezone(timedelta(minutes=offset)))
        require(when <= parse_time(cutoff), "invalid_business_date")
        return when.astimezone(timezone.utc).date().isoformat()
    except Reject:
        raise
    except (ValueError, OverflowError):
        raise Reject("invalid_business_date") from None


def rows(path: Path) -> list[list[str]]:
    raw = _text(path)
    check_quotes(raw)
    try:
        return list(csv.reader(io.StringIO(raw, newline=""), strict=True))
    except csv.Error:
        raise Reject("malformed_csv") from None


def add(problems: list, side: str, table: str, row: int, field: str, code: str) -> None:
    if len(problems) < 100:
        problems.append(dict(side=side, table=table, record=row, field=field, code=code,
                             repair=REPAIR.get(code, "Check this field against the export contract.")))


def associate(value: str, choices: dict[str, str], parent: str) -> str:
    parts = [part.strip() for part in re.split("[;,|]", value)]
    require(len(set(parts)) == len(parts) and all(key(k) for k in parts), "ambiguous_association")
    if len(parts) == 1:
        require(parent not in choices or choices[parent] == parts[0], "ambiguous_association")
        return parts[0]
    selected = choices.get(parent)
    require(selected in parts, "ambiguous_association")
    return selected


def normalize_side(source: Path, out: Path, side: str, rule: dict, control: dict,
                   problems: list) -> None:
    """Keep identifiers local. Row numbers count records including the header."""
    manifest = read_json(source / "manifest.json")
    info = Manifest.from_json(manifest)
    shape(control, "batch expected_pages ids aliases primary")
    require(control["batch"] == info.batch and natural(control["expected_pages"], 1) == info.pages,
            "incomplete_pages", 4)
    expected = shape(control["ids"], "accounts contacts deals")
    aliases = shape(control["aliases"], "contact_id deal_id")
    primary = shape(control["primary"], "contacts_branch deals_branch deals_contact")
    for group in [*aliases.values(), *primary.values()]:
        require(type(group) is dict and all(key(x) and key(y) for x, y in group.items()), "invalid_crosswalk")
    for group in aliases.values():
        require(len(set(group.values())) == len(group), "duplicate_identity")
    stages = {normalize(k): v for k, v in rule["stages"].items()}
    seen: dict[str, set[str]] = {t: set() for t in TABLES}
    out.mkdir()
    for t, fields in TABLES.items():
        data = rows(source / (t + ".csv"))
        header = [normalize(x) for x in data[0]] if data else []
        require(header and all(header) and len(header) == len(set(header)), "duplicate_header")
        cols = {k: normalize(v) for k, v in rule["columns"][t].items()}
        missing = [k for k in fields if cols[k] not in header]
        for field in missing:
            add(problems, side, t, 1, field, "missing_header")
        if missing:
            continue
        indices = {f: header.index(cols[f]) for f in fields}
        with (out / (t + ".csv")).open("x", encoding="utf8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
            writer.writeheader()
            for number, record in enumerate(data[1:], 2):
                if len(record) != len(header):
                    add(problems, side, t, number, "row", "wrong_column_count")
                    continue
                item = {f: record[i].strip() for f, i in indices.items()}
                field = PRIMARY[t]
                try:
                    raw_id = key(item[field])
                    item[field] = aliases.get(field, {}).get(raw_id, raw_id)
                    identity = item[field]
                    require(identity not in seen[t], "duplicate_identity")
                    seen[t].add(identity)
                    if t == "accounts":
                        for field in ("parent_id", "owner"):
                            key(item[field])
                        field = "parent_id"
                        require(item[field] != identity, "parent_is_branch")
                        field = "company"
                        require(bool(item[field]), "missing_company")
                    else:
                        field = "branch_id"
                        item[field] = associate(item[field], primary[t + "_branch"], raw_id)
                        require(item[field] in seen["accounts"], "missing_branch", 4)
                    if t == "deals":
                        field = "contact_id"
                        contact = associate(item[field], primary["deals_contact"], raw_id)
                        item[field] = aliases[field].get(contact, contact)
                        require(item[field] in seen["contacts"], "missing_contact", 4)
                        field = "stage"
                        require(normalize(item[field]) in stages, "unknown_stage")
                        item[field] = stages[normalize(item[field])]
                        field = "currency"
                        item[field] = item[field].upper()
                        money("0", item[field])
                        field = "amount"
                        item[field] = amount(item[field], rule, item["currency"])
                        field = "opened_on"
                        item[field] = opened(item[field], info.cutoff, rule["utc_offset"])
                except Reject as exc:
                    add(problems, side, t, number, field, exc.code)
                    continue
                writer.writerow(item)
        roster = expected[t]
        require(type(roster) is list and all(key(x) for x in roster), "invalid_population")
        if not (len(data) - 1 == info.counts[t] == len(roster) == len(set(roster))
                and set(roster) == seen[t]):
            add(problems, side, t, 0, PRIMARY[t], "population_mismatch")
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf8")


def prepare(exports: Path, mapping: Path, steward: Path, output: Path) -> tuple[dict, int]:
    require(not output.exists() and not output.is_symlink(), "choose_new_folder")
    config = read_json(mapping)
    validate_map(config)
    roster = shape(read_json(steward), "schema owner workspace scope cutoff map_revision "
                   "export_origin roster_origin source staged")
    require(roster["schema"] == "export-roster/1" and roster["owner"] == "territory-control"
            and key(roster["export_origin"]).casefold() != key(roster["roster_origin"]).casefold()
            and natural(roster["map_revision"], 1) == config["revision"], "unverified_roster", 4)
    problems: list[dict] = []
    with tempfile.TemporaryDirectory(prefix=".prepare-", dir=output.parent) as work:
        stage = Path(work) / "checked"
        stage.mkdir()
        for side in SIDES:
            try:
                path = exports / side
                source = Manifest.from_json(read_json(path / "manifest.json"))
                require((source.workspace, source.scope, source.cutoff) ==
                        (roster["workspace"], roster["scope"], roster["cutoff"]), "wrong_roster", 4)
                normalize_side(path, stage / side, side, config[side], roster[side], problems)
            except Reject as exc:
                add(problems, side, "export", 0, "control", exc.code)
        if problems:
            hold = any(p["code"] in {"population_mismatch", "incomplete_pages", "incomplete_population",
                       "ambiguous_association", "wrong_roster", "missing_branch", "missing_contact"}
                       for p in problems)
            return dict(state="UNVERIFIED" if hold else "INVALID", issues=problems, error="check_export_fields",
                        limit=100, output_created=False, external_actions=0), 4 if hold else 2
        for doc in ("crosswalk.json", "registry.json"):
            (stage / doc).write_text(json.dumps(read_json(exports / doc), indent=2) + "\n", encoding="utf8")
        # Bind the current mapping and independent roster to subsequent references.
        audit = dict(schema="preparation/1", map_revision=config["revision"],
                     map_digest=digest(config), roster_digest=digest(roster))
        (stage / "preparation.json").write_text(json.dumps(audit, indent=2) + "\n", encoding="utf8")
        case = Case.load(stage)
        result = compare(case)
        output.mkdir()
        # Never replace an existing directory. The receipt appears only after every file.
        for file in sorted(stage.rglob("*")):
            dest = output / file.relative_to(stage)
            if file.is_dir():
                dest.mkdir()
            else:
                with dest.open("xb") as target:
                    target.write(file.read_bytes())
        report = dict(schema="prepared-case/1", snapshot=case.signature, authority="none",
                      state="HOLD" if result["status"] == "REVIEW" else "REVIEW",
                      independent_roster="CHECKED", issues=len(result["review"]),
                      population_issues=len(result["population_issues"]),
                      totals_cents=result["totals_cents"], output_created=True, external_actions=0)
        with (output / "receipt.json").open("x", encoding="utf8") as stream:
            stream.write(json.dumps(report, indent=2) + "\n")
    return report, 3 if report["state"] == "HOLD" else 0


def draft_map(exports: Path, mapping: Path, output: Path) -> None:
    """Propose only the external keys. A steward must choose every target."""
    rule = read_json(mapping)
    validate_map(rule)
    a, b = (Manifest.from_json(read_json(exports / s / "manifest.json")) for s in SIDES)
    a.comparable(b)
    data = rows(exports / "source/accounts.csv")
    header = [normalize(h) for h in data[0]] if data else []
    col = normalize(rule["source"]["columns"]["accounts"]["branch_id"])
    require(header.count(col) == 1 and all(len(r) == len(header) for r in data[1:]), "missing_header")
    ids = [key(r[header.index(col)].strip()) for r in data[1:]]
    require(len(ids) == len(set(ids)) == a.counts["accounts"], "population_mismatch", 4)
    candidate = dict(schema="branch-map/1", workspace=a.workspace, source=a.source, target=b.source,
                     revision=a.mapping_revision,
                     mappings=[dict(external_id=k, branch_id=None, approved=False,
                                    valid_from=None, valid_until=None) for k in sorted(ids)])
    with output.open("x", encoding="utf8") as stream:
        stream.write(json.dumps(candidate, indent=2) + "\n")


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--exports", type=Path)
    p.add_argument("--map", type=Path)
    for side in SIDES:
        p.add_argument("--" + side + "-graph", type=Path, help="Use mg.crm-import/1 with --template")
    p.add_argument("--roster", type=Path)
    p.add_argument("--out", required=True, type=Path)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--template", nargs=2, choices=PROFILES, metavar=("FROM", "TO"),
                      help="Choose record-labels or object-fields for each export, in source then staged order")
    mode.add_argument("--draft-crosswalk", action="store_true")
    args = p.parse_args()
    try:
        require(not args.out.exists(), "choose_new_folder")
        require(args.template or not (args.source_graph or args.staged_graph), "profile_requires_template")
        if args.template:
            draft = template(*args.template)
            for side in SIDES:
                file = getattr(args, side + "_graph")
                if file:
                    apply_graph_profile(draft[side], file)
            with args.out.open("x", encoding="utf8") as stream:
                stream.write(json.dumps(draft, indent=2) + "\n")
            answer, status = dict(state="DRAFT", confirmed=False), 0
        elif args.draft_crosswalk:
            require(args.exports and args.map, "missing_export_or_map")
            draft_map(args.exports, args.map, args.out)
            answer, status = dict(state="DRAFT", approved=False), 0
        else:
            require(args.exports and args.map and args.roster, "missing_export_map_or_roster")
            answer, status = prepare(args.exports, args.map, args.roster, args.out)
    except Reject as exc:
        status = exc.status
        answer = dict(state={4: "UNVERIFIED", 5: "UNAVAILABLE"}.get(status, "INVALID"), error=exc.code,
                      repair=REPAIR.get(exc.code, "Review the export, map and independent scope."))
    except (OSError, ValueError, TypeError, KeyError, OverflowError):
        answer, status = dict(state="UNAVAILABLE", error="storage_or_contract_error"), 5
    print(json.dumps(answer, indent=2))
    return status


if __name__ == "__main__":
    raise SystemExit(main())
