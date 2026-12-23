"""Local steward-controlled queue for a host that protects its files and identifies its operator."""
from __future__ import annotations

import argparse
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .comparison import Case
from .inputs import Reject, digest, key, natural, parse_time, read_json, require, shape
from .review import Access, SiteControl, admit_register, commit, preview, queue, start, status

EVENTS = """CREATE TABLE IF NOT EXISTS operator_events (
    sequence INTEGER PRIMARY KEY, event TEXT NOT NULL UNIQUE, snapshot TEXT NOT NULL,
    reference TEXT NOT NULL, grant TEXT NOT NULL, fingerprint TEXT NOT NULL,
    receipt TEXT NOT NULL
)"""
ACTIONS = ("correct", "decline", "restore")


def authorize(case: Case, folder: Path, trust: Path, operator: str, at: str,
              export: bool = False) -> tuple[Access, dict]:
    """The trusted host reloads the grant, independent controls and current custody."""
    grant = shape(read_json(trust / "grant.json"), "schema workspace revision role operator valid_from "
                  "valid_until revoked can_export export_origins reference_origins expected_revision "
                  "site_digest queue")
    require(grant["schema"] == "review-grant/1" and grant["role"] == "operations"
            and grant["workspace"] == case.source.manifest.workspace
            and grant["operator"] == key(operator) and grant["revoked"] is False
            and (not export or grant["can_export"] is True)
            and parse_time(grant["valid_from"]) <= parse_time(at) < parse_time(grant["valid_until"]),
            "grant_denied", 5)
    visible = set()
    require(isinstance(grant["queue"], dict), "invalid_queue")
    for deal, assignment in grant["queue"].items():
        shape(assignment, "owner due")
        parse_time(assignment["due"])
        require(key(deal) in case.source.deals, "out_of_scope", 5)
        if key(assignment["owner"]) == operator:
            visible.add(deal)
    for origin in ("export_origins", "reference_origins"):
        require(isinstance(grant[origin], list) and all(key(v) for v in grant[origin]), "origins")
    if (folder / "preparation.json").exists():
        roster = read_json(trust / "roster.json")
        receipt = read_json(folder / "receipt.json")
        require(read_json(folder / "preparation.json")["roster_digest"] == digest(roster)
                and roster["export_origin"] in grant["export_origins"]
                and roster["roster_origin"] in grant["reference_origins"]
                and receipt.get("snapshot") == case.signature and receipt.get("output_created") is True,
                "current_roster_or_receipt_changed", 4)
    evidence = read_json(trust / "site.json")
    control = SiteControl(evidence, grant["expected_revision"], grant["site_digest"],
                          frozenset(grant["export_origins"]), frozenset(grant["reference_origins"]))
    access = Access(frozenset(visible), natural(grant["revision"], 1), digest(grant))
    access = admit_register(case, read_json(folder / "registry.json"), access, control, now=at)
    require(access.admission != "HOLD", "unproven_control", 4)
    return access, grant


def work(db: sqlite3.Connection, case: Case, access: Access, grant: dict, *, find: str | None = None):
    state = status(db, case)
    last = {ref: (seq, json.loads(raw)) for ref, seq, raw in db.execute(
        "SELECT reference, sequence, receipt FROM operator_events WHERE snapshot=? ORDER BY sequence",
        (case.signature,))}
    for unit in queue(case, state, access, include_matches=True):
        decision, = unit.members
        public = decision.public(case)
        ref = public["deal"]
        if find is not None and ref != find:
            continue
        previous, record = last.get(ref, (0, {}))
        item = grant["queue"][decision.deal_id]
        actions = []
        if decision.deal_id not in access.quarantined:
            if decision.reason == "BRANCH_MISMATCH":
                actions.append("correct")
            if decision.reason == "MATCH" and state.last.get(decision.deal_id, {}).get("action") == "correct":
                actions.append("restore")
        if decision.reason != "MATCH":
            actions.append("decline")
        if find is None and decision.reason == "MATCH":
            continue
        view = digest([unit.token, access.signature, previous, actions, item])
        yield unit, dict(reference=ref, reason=public["reason"], currency=public["currency"],
                         exposure_minor=public["exposure_cents"], state=public["state"],
                         expected=public["expected_branch"], observed=public["staged_branch"],
                         evidence=public["evidence"], next=public["next"], owner=item["owner"],
                         due=item["due"], view=view, actions=actions, prior=record.get("decision"))


def remember_assignments(db, case, access, grant, at):
    """Keep the first deadline across operator grants for this exact source snapshot."""
    db.execute("""CREATE TABLE IF NOT EXISTS case_assignments(
        snapshot TEXT NOT NULL, reference TEXT NOT NULL, revision INTEGER NOT NULL,
        operator TEXT NOT NULL, due TEXT NOT NULL, observed_at TEXT NOT NULL,
        PRIMARY KEY(snapshot,reference,revision))""")
    revision = grant["revision"]
    for deal in sorted(access.visible):
        ref = case.reference("deal", deal)
        assignment = grant["queue"][deal]
        due, owner = assignment["due"], assignment["owner"]
        previous = db.execute("""SELECT revision, operator, due, observed_at FROM case_assignments
            WHERE snapshot=? AND reference=? ORDER BY revision DESC LIMIT 1""", (case.signature, ref)).fetchone()
        if previous:
            require(previous[2] == due, "original_deadline_changed", 5)
            require(revision > previous[0] or (revision == previous[0] and owner == previous[1]),
                    "stale_assignment", 5)
            if revision == previous[0]:
                continue
            require(at >= previous[3], "assignment_clock", 5)
        db.execute("INSERT INTO case_assignments VALUES(?,?,?,?,?,?)",
                   (case.signature, ref, revision, owner, due, at))


def desk(folder: Path, trust: Path, db_path: Path, operator: str, at: str, *,
         ref: str | None = None, event: str | None = None, action: str | None = None,
         view: str | None = None, export: bool = False) -> dict[str, Any]:
    """Caller authenticates the operator. The ID is never a bearer credential."""
    case = Case.load(folder)
    access, grant = authorize(case, folder, trust, operator, at, export)
    require(not action or (action in ACTIONS and event and ref and view), "decision_arguments")
    require(not export or not (action or event), "queue_export_only")
    if event:
        key(event)
    if ref is not None:
        require(case.resolve(ref, reference_only=True) in access.visible, "outside_grant", 5)

    def current() -> Access:
        require(Case.load(folder).signature == case.signature, "stale_export", 5)
        return authorize(case, folder, trust, operator, at, export)[0]

    with closing(sqlite3.connect(db_path, isolation_level=None, timeout=10)) as db:
        db.execute("PRAGMA synchronous=FULL")
        db.execute("BEGIN IMMEDIATE")
        tables = {x[0] for x in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        require(tables <= {"corrections", "review_requests", "operator_events", "case_assignments"}, "wrong_database", 5)
        start(db)
        db.execute(EVENTS)
        require(not db.execute("SELECT 1 FROM operator_events WHERE snapshot<>? LIMIT 1",
                               (case.signature,)).fetchone(), "different_snapshot", 5)
        status(db, case)
        remember_assignments(db, case, access, grant, at)
        fingerprint = digest([case.signature, operator, ref, event, action, view])
        prior = db.execute("SELECT grant, reference, fingerprint, receipt FROM operator_events WHERE event=?",
                           (event,)).fetchone() if event else None
        if prior:
            require(prior[0] == access.signature and
                    case.resolve(prior[1], reference_only=True) in access.visible, "stale_grant", 5)
            require(action is None or fingerprint == prior[2], "event_conflict", 5)
            require(ref is None or prior[1] == ref, "event_conflict", 5)
            response = dict(schema="decision-readback/1", receipt=json.loads(prior[3]),
                            replay=True, changes=0, authority="none", external_actions=0)
        elif event and not action:
            raise Reject("unknown_event", 4)
        else:
            rows = list(work(db, case, access, grant, find=ref))
            require(ref is None or len(rows) == 1, "reference_not_visible", 5)
            if action is None:
                visible = [item for _, item in rows]
                response = dict(schema="branch-queue/1", snapshot=case.signature, as_of=at,
                                operator=operator, grant_revision=grant["revision"],
                                admission=access.admission, items=visible, authority="none",
                                state="HOLD" if any(t["state"] == "HOLD" for t in visible) else "REVIEW",
                                external_actions=0)
            else:
                unit, shown = rows[0]
                require(view == shown["view"] and action in shown["actions"], "stale_or_disabled_action", 5)
                effects = []
                if action != "decline":
                    request = preview(case, status(db, case), unit, access, reviewer=operator,
                                      at=at, expires=grant["valid_until"], restore=action == "restore")
                    applied = commit(db, case, request, approved=True, reviewer=operator, now=at,
                                     current_access=current)
                    effects = applied["receipt"]["effects"]
                receipt = dict(schema="operator-receipt/1", snapshot=case.signature, event=event,
                               reference=ref, owner=operator, due=shown["due"], decision=action,
                               at=at, reason=shown["reason"], effects=effects, authority="none")
                db.execute("INSERT INTO operator_events(event,snapshot,reference,grant,fingerprint,receipt)"
                           " VALUES(?,?,?,?,?,?)", (event, case.signature, ref, access.signature,
                                                  fingerprint, json.dumps(receipt, sort_keys=True)))
                response = dict(schema="decision-readback/1", receipt=receipt,
                                replay=False, changes=len(effects), authority="none", external_actions=0)
        require(current().signature == access.signature, "grant_changed", 5)
        db.commit()
        return response


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("input", "steward", "db"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--operator", required=True)
    parser.add_argument("--at", help="Explicit UTC rehearsal clock. Defaults to current UTC.")
    parser.add_argument("--ref", help="Open one redacted reference, including a repaired case")
    parser.add_argument("--event", help="Read a receipt, or name a new decision")
    parser.add_argument("--decide", choices=ACTIONS)
    parser.add_argument("--view", help="Exact view from the current queue or open case")
    parser.add_argument("--out", type=Path, help="Create a new private queue after checking export access")
    args = parser.parse_args()
    at = args.at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    try:
        require(args.out is None or not args.out.exists(), "choose_new_file")
        response = desk(args.input, args.steward, args.db, args.operator, at, ref=args.ref,
                        event=args.event, action=args.decide, view=args.view, export=bool(args.out))
        if args.out:
            with args.out.open("x", encoding="utf8") as stream:
                stream.write(json.dumps(response, indent=2) + "\n")
        print(json.dumps(response, indent=2))
        return 3 if response.get("state") == "HOLD" else 0
    except Reject as exc:
        print(json.dumps(dict(error=exc.code, state={2: "INVALID", 4: "UNVERIFIED"}.get(exc.status, "UNAVAILABLE"))))
        return exc.status
    except (OSError, sqlite3.Error, ValueError, TypeError, KeyError):
        print(json.dumps(dict(state="UNAVAILABLE", error="check_steward_input_and_storage")))
        return 5


if __name__ == "__main__":
    raise SystemExit(main())
