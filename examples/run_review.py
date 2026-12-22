"""Complete a fictional migration handoff in a fresh temporary directory."""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from crm_reconcile.desk import desk
from crm_reconcile.inputs import Reject, read_json, require
from crm_reconcile.prepare import prepare


def rehearse(home: Path) -> dict:
    source = ROOT / "examples/import"
    trust, book, journal = home / "controls", home / "book", home / "review.sqlite"
    shutil.copytree(source / "steward", trust)
    result, status = prepare(source / "exports", source / "map.json", trust / "roster.json", book)
    require(status == 3 and result["totals_cents"]["USD"]["held"] == 4650001, "expected_hold")

    def view(**options):
        return desk(book, trust, journal, "west-review", "2026-12-01T12:00:00Z", **options)

    queue = view(export=True)
    item, = queue["items"]
    ref = item["reference"]
    require("FX9001" not in json.dumps(queue), "private_key")
    decline = view(ref=ref, view=item["view"], event="decision-21", action="decline")
    after = view(ref=ref)["items"][0]
    require(after["prior"] == "decline" and after["state"] == "HOLD" and not decline["changes"],
            "decline_did_not_hold")
    request = dict(ref=ref, view=after["view"], event="decision-22", action="correct")
    fixed = view(**request)
    # Discard the reply and use a new connection, just as after a local interruption.
    receipt = view(event=request["event"])
    retry = view(**request)
    require(receipt["receipt"] == retry["receipt"] == fixed["receipt"]
            and retry["changes"] == 0 and fixed["changes"] == 1, "replay")
    resolved = view(ref=ref)["items"][0]
    require(resolved["reason"] == "MATCH" and not view()["items"], "failed_readback")
    undo = view(ref=ref, view=resolved["view"], event="decision-23", action="restore")
    reopened = view(ref=ref)["items"][0]
    require(undo["changes"] == 1 and reopened["reason"] == item["reason"]
            and reopened["due"] == item["due"], "wrong_restore")
    grant = read_json(trust / "grant.json")
    grant["revoked"] = True
    (trust / "grant.json").write_text(json.dumps(grant), encoding="utf8")
    try:
        view(export=True)
    except Reject as ex:
        require(ex.code == "grant_denied", "unexpected_denial")
    else:
        raise AssertionError("revocation")
    return dict(schema="rehearsal/1", currency="USD", held_minor=item["exposure_minor"],
                original=queue, decline=decline, correction=fixed, readback=receipt, retry=retry,
                restored=undo, reopened=reopened, revoked_export="DENIED",
                authority="none", external_actions=0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as work:
        report = rehearse(Path(work))
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print("USD 46,500.01 held on the wrong branch. EUR 18.24 stays separate.")
        print("The steward chose the primary site. The operator declined, then reviewed a correction.")
        print("One local change. Readback recovered the receipt. Retry added zero changes.")
        print("Undo reopened the same case with its original due date. Revocation blocked export.")
