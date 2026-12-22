"""Explain where an apparently balanced CRM import moved open exposure."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
from typing import Any

from .baseline import EXAMPLE
from .comparison import Case, compare, decide
from .inputs import Reject, require


def exposure(case: Case) -> dict[str, Any]:
    """Build a two-sided ledger. A changed currency contributes a separate leg in each unit."""
    summary = compare(case)
    decisions = {d.deal_id: d for d in decide(case)}
    book: dict[str, dict[str, Counter[str]]] = defaultdict(lambda: defaultdict(Counter))
    legs = []
    for key in sorted(case.source.deals.keys() | case.staged.deals.keys()):
        decision = decisions[key]
        owners: dict[str, str] = {}
        values: dict[str, tuple[str, int]] = {}
        for label, snap in (("source", case.source), ("staged", case.staged)):
            deal = snap.deals.get(key)
            if not deal or deal.stage != "open":
                continue
            owner = str(case.reference("owner", snap.accounts[deal.branch_id].owner))
            owners[label] = owner
            values[label] = (deal.currency, deal.cents)
            row = book[deal.currency][owner]
            row[label] += deal.cents
            if label == "staged":
                row["matched" if decision.reason == "MATCH" else "held"] += deal.cents
        if not values:
            continue
        if len(values) != 2:
            kind = "EXIT" if "source" in values else "ENTRY"
        elif values["source"][0] != values["staged"][0]:
            kind = "CURRENCY_CHANGE"
        elif owners["source"] != owners["staged"]:
            kind = "OWNER_MOVE"
        elif values["source"] != values["staged"]:
            kind = "AMOUNT_CHANGE"
        else:
            kind = "RETAINED"
        if kind != "RETAINED" or decision.reason != "MATCH":
            legs.append(dict(deal=case.reference("deal", key), movement=kind,
                             check=decision.reason, owners=owners, amounts=values))
    ledger = []
    for unit, owners_by_name in sorted(book.items()):
        totals = summary["totals_cents"][unit]
        for field, expected in (("source", "source"), ("staged", "raw"), ("held", "held")):
            require(sum(r[field] for r in owners_by_name.values()) == totals[expected], "ledger_gap")
        for owner, item in sorted(owners_by_name.items()):
            require(item["matched"] + item["held"] == item["staged"], "owner_gap")
            ledger.append(dict(owner=owner, currency=unit, original=item["source"], imported=item["staged"],
                               change=item["staged"] - item["source"], held=item["held"],
                               matched=item["matched"]))
    return dict(schema="owner-movement/1", mode="diagnostic", unit="minor", authority="none",
                snapshot=case.signature, equal_totals=summary["blind_pass"], changes=legs, owners=ledger,
                population_issues=summary["population_issues"],
                next="Check the site register independently before relying on a matched row.")


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path, nargs="?", default=EXAMPLE)
    args = cli.parse_args()
    try:
        print(json.dumps(exposure(Case.load(args.folder)), indent=2))
    except (OSError, Reject, ValueError, KeyError):
        cli.error("Review the source, staged files and crosswalk.")


if __name__ == "__main__":
    main()
