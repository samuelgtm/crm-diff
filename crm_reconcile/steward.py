"""Compile separately controlled membership and territory extracts into a disabled review draft."""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from .inputs import Reject, digest, key, natural, parse_time, read_json, require, shape


def table(path: Path, columns: str):
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f, strict=True)
        fields = columns.split()
        require(next(reader, []) == fields, "wrong_header")
        for n, row in enumerate(reader, 2):
            require(len(row) == len(fields) and n <= 600001 and all(v.strip() == v for v in row), "invalid_row")
            yield dict(zip(fields, row))


def assemble(folder: Path) -> dict:
    """No path to the import, comparison or staged CRM rows is accepted here."""
    rule = shape(read_json(folder / "scope.json"), "workspace scope source target cutoff mapping_revision "
                 "source_batch target_batch source_pages target_pages export_origin roster_origin "
                 "revision valid_from valid_until operator grant_revision")
    for item in ("workspace", "scope", "source", "target", "source_batch", "target_batch", "export_origin",
                 "roster_origin", "revision", "operator"):
        key(rule[item])
    require(rule["export_origin"].casefold() != rule["roster_origin"].casefold()
            and rule["source"] != rule["target"]
            and parse_time(rule["valid_from"]) <= parse_time(rule["cutoff"]) < parse_time(rule["valid_until"]),
            "control_scope")
    base = {k: rule[k] for k in ("workspace", "scope", "cutoff")}
    site = dict(base, schema="site-control/1", purpose="territory-review", owner="territory-control",
                source=rule["source"], target=rule["target"], revision=rule["revision"],
                source_batch=rule["source_batch"], target_batch=rule["target_batch"], bindings={}, population={},
                mapping_revision=natural(rule["mapping_revision"], 1), valid_from=rule["valid_from"],
                valid_until=rule["valid_until"])
    roster = dict(base, schema="export-roster/1", owner="territory-control", export_origin=rule["export_origin"],
                  roster_origin=rule["roster_origin"], map_revision=rule["mapping_revision"])
    for side, label in (("source", "source"), ("staged", "target")):
        roster[side] = dict(batch=rule[label+"_batch"], expected_pages=natural(rule[label+"_pages"], 1),
                            ids={"accounts": [], "contacts": [], "deals": []},
                            aliases={"contact_id": {}, "deal_id": {}},
                            primary={"contacts_branch": {}, "deals_branch": {}, "deals_contact": {}})
    seen, aligned = set(), set()
    for row in table(folder/"members.csv", "side table export_id stable_id primary_branch primary_contact"):
        side, table_name = row["side"], row["table"]
        require(side in ("source", "staged") and table_name in roster[side]["ids"], "unknown_side_or_table")
        src, dst = key(row["export_id"]), key(row["stable_id"])
        require((side, table_name, src) not in seen and (side, table_name, dst) not in aligned, "duplicate_identity")
        seen.add((side, table_name, src))
        aligned.add((side, table_name, dst))
        rec = roster[side]
        rec["ids"][table_name].append(dst)
        if src != dst:
            require(table_name != "accounts", "use_the_branch_crosswalk")
            rec["aliases"][table_name[:-1]+"_id"][src] = dst
        if row["primary_branch"]:
            require(table_name != "accounts", "primary_scope")
            rec["primary"][table_name+"_branch"][src] = key(row["primary_branch"])
        if row["primary_contact"]:
            require(table_name == "deals", "primary_scope")
            rec["primary"]["deals_contact"][src] = key(row["primary_contact"])
    for row in table(folder/"sites.csv", "branch destination"):
        a, b = key(row["branch"]), key(row["destination"])
        require(a not in site["bindings"] and ("source", "accounts", a) in aligned
                and ("staged", "accounts", b) in aligned, "check_site")
        site["bindings"][a] = b
    queue = {}
    for row in table(folder/"obligations.csv", "deal branch currency cents reviewer due"):
        deal, branch = key(row["deal"]), key(row["branch"])
        require(deal not in site["population"] and branch in site["bindings"] and
                row["currency"] in ("USD", "EUR", "GBP", "CAD") and
                re.fullmatch("0|[1-9][0-9]{0,15}", row["cents"]), "obligation")
        site["population"][deal] = [branch, row["currency"], natural(int(row["cents"]))]
        if row["reviewer"] or row["due"]:
            require(parse_time(row["due"]) >= parse_time(rule["cutoff"]), "assignment_due")
            queue[deal] = dict(owner=key(row["reviewer"]), due=row["due"])
    for side in ("source", "staged"):
        require(set(roster[side]["ids"]["deals"]) == set(site["population"]), "population_mismatch", 4)
        for ids in roster[side]["ids"].values():
            ids.sort()
    grant = dict(schema="review-grant/1", workspace=rule["workspace"], revision=natural(rule["grant_revision"], 1),
                 role="operations", operator=rule["operator"], valid_from=rule["cutoff"],
                 valid_until=site["valid_until"], revoked=True, can_export=False,
                 export_origins=[rule["export_origin"]], reference_origins=[rule["roster_origin"]],
                 expected_revision=rule["revision"], site_digest=digest(site), queue=queue)
    return {"roster": roster, "site": site, "grant": grant}


def main() -> int:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("controls", type=Path)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    try:
        require(not args.out.exists() and not args.out.is_symlink(), "choose_new_directory")
        result = assemble(args.controls)
        with TemporaryDirectory(dir=args.out.parent) as tmp:
            root = Path(tmp) / "review"
            root.mkdir()
            for name, data in result.items():
                (root/(name+".json")).write_text(json.dumps(data, indent=2)+"\n", encoding="utf8")
            require(not args.out.exists(), "choose_new_directory")
            root.rename(args.out)
        print("DRAFT. The grant is disabled. Have the control owner verify the inputs and approve access separately.")
        return 0
    except Reject as ex:
        print(json.dumps(dict(error=ex.code, authority="none")))
        return ex.status
    except (OSError, csv.Error, ValueError, TypeError, KeyError):
        print("UNAVAILABLE. Check controls, CSV shape and output directory.")
        return 5


if __name__ == "__main__":
    raise SystemExit(main())
