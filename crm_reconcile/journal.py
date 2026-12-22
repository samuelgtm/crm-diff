"""Append-only local corrections. An approval is data supplied by a trusted operator."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .comparison import POLICY, Case, decide
from .inputs import Reject, digest, key, natural, parse_time, require, shape

FIELDS = ("schema workspace event_id snapshot crosswalk_revision policy expected_revision "
          "deal from_branch to_branch action restore_event reviewer reason reviewed_at expires_at approved")
DDL = """
CREATE TABLE IF NOT EXISTS corrections (
  revision INTEGER PRIMARY KEY CHECK (revision > 0),
  event_id TEXT UNIQUE NOT NULL,
  snapshot TEXT NOT NULL,
  request_hash TEXT NOT NULL,
  approval TEXT NOT NULL,
  receipt TEXT NOT NULL
)
"""


@dataclass(frozen=True, slots=True)
class State:
    revision: int
    changes: dict[str, str]
    last: dict[str, dict[str, Any]]


def _state(db: sqlite3.Connection, case: Case) -> State:
    changes: dict[str, str] = {}
    last: dict[str, dict[str, Any]] = {}
    count = 0
    for seq, signature, request_hash, data in db.execute(
            "SELECT revision, snapshot, request_hash, approval FROM corrections ORDER BY revision"):
        require(signature == case.signature, "different_snapshot", 5)
        item = json.loads(data)
        require(seq == count + 1 and digest(item) == request_hash, "inconsistent_history", 5)
        deal = item["deal"]
        require(deal in case.staged.deals and
                changes.get(deal, case.staged.deals[deal].branch_id) == item["from_branch"],
                "inconsistent_history", 5)
        changes[deal] = item["to_branch"]
        last[deal] = item
        count = seq
    return State(count, changes, last)


def read_state(path: Path | None, case: Case) -> State:
    """Opening an uninitialized view does not create the database."""
    if path is None or not path.exists():
        return State(0, {}, {})
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='corrections'").fetchone():
            return _state(db, case)
        require(not db.execute("SELECT 1 FROM sqlite_master").fetchone(), "wrong_database", 5)
        return State(0, {}, {})


def _transition(case: Case, state: State, deal: str,
                restore: str | None) -> tuple[str, str, str]:
    key(deal)
    current = case.with_staged(state.changes)
    require(deal in current.deals, "unknown_deal", 5)
    before = current.deals[deal].branch_id
    if restore is not None:
        key(restore)
        previous = state.last.get(deal)
        if (not previous or previous["event_id"] != restore
                or previous["action"] != "correct" or previous["to_branch"] != before):
            raise Reject("restore_superseded", 5)
        return before, previous["from_branch"], "restore"
    assessment = next(d for d in decide(case, state.changes) if d.deal_id == deal)
    if assessment.reason != "BRANCH_MISMATCH" or assessment.expected is None:
        raise Reject("requires_source_review", 5)
    return before, assessment.expected, "correct"


def draft(case: Case, state: State, deal: str, event_id: str, reviewer: str, reason: str,
          reviewed_at: str, expires_at: str, restore: str | None = None) -> dict[str, Any]:
    """Bind an unapproved proposal to the exact reviewed view."""
    before, after, action = _transition(case, state, deal, restore)
    require(parse_time(reviewed_at) < parse_time(expires_at), "invalid_approval_window")
    require(type(reason) is str and 0 < len(reason.strip()) <= 256 and len(reason) <= 256,
            "invalid_reason")
    return {
        "schema": "correction/1", "workspace": case.source.manifest.workspace,
        "event_id": key(event_id), "snapshot": case.signature,
        "crosswalk_revision": case.walk.revision, "policy": POLICY,
        "expected_revision": state.revision, "deal": deal, "from_branch": before,
        "to_branch": after, "action": action, "restore_event": restore,
        "reviewer": key(reviewer), "reason": reason, "reviewed_at": reviewed_at,
        "expires_at": expires_at, "approved": False,
    }


def _validate(item: dict[str, Any], case: Case, state: State, now: str) -> None:
    require(item["approved"] is True, "approval_required", 5)
    require(natural(item["expected_revision"]) == state.revision, "stale_revision", 5)
    require(natural(item["crosswalk_revision"], 1) == case.walk.revision, "stale_map", 5)
    expected = draft(case, state, item["deal"], item["event_id"], item["reviewer"], item["reason"],
                     item["reviewed_at"], item["expires_at"], item["restore_event"])
    require(item == {**expected, "approved": True}, "proposal_changed", 5)
    require(parse_time(item["reviewed_at"]) <= parse_time(now) < parse_time(item["expires_at"]),
            "approval_outside_window", 5)


def append_reviewed(db: sqlite3.Connection, case: Case, state: State, item: dict[str, Any],
                    now: str) -> dict[str, Any]:
    """Append inside the caller's write transaction. Idempotency belongs to its outer request."""
    require(db.in_transaction, "transaction_required", 5)
    shape(item, FIELDS)
    _validate(item, case, state, now)
    event, fingerprint = key(item["event_id"]), digest(item)
    revision = state.revision + 1
    receipt = {
        "schema": "correction-receipt/1", "event_id": event,
        "snapshot": case.signature, "revision": revision,
        "deal": case.reference("deal", item["deal"]),
        "before": case.reference("branch", item["from_branch"]),
        "after": case.reference("branch", item["to_branch"]),
        "action": item["action"], "recorded_at": now,
    }
    db.execute("INSERT INTO corrections VALUES (?,?,?,?,?,?)",
               (revision, event, case.signature, fingerprint,
                json.dumps(item, sort_keys=True), json.dumps(receipt, sort_keys=True)))
    return receipt


def apply_local(path: Path, case: Case, item: dict[str, Any], now: str,
                checkpoint: Callable[[str], None] | None = None) -> dict[str, Any]:
    """Serialize review and append. A lost acknowledgment can be read back by event ID."""
    shape(item, FIELDS)
    event, fingerprint = key(item["event_id"]), digest(item)
    require(item["snapshot"] == case.signature, "different_snapshot", 5)
    with closing(sqlite3.connect(path, timeout=10, isolation_level=None)) as db:
        db.execute("PRAGMA synchronous=FULL")
        db.execute("BEGIN IMMEDIATE")
        try:
            tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            require(tables <= {"corrections"}, "wrong_database", 5)
            db.execute(DDL)
            state = _state(db, case)
            prior = db.execute("SELECT request_hash, receipt FROM corrections WHERE event_id=?",
                               (event,)).fetchone()
            if prior:
                require(prior[0] == fingerprint, "event_conflict", 5)
                db.rollback()
                return {"receipt": json.loads(prior[1]), "changes": 0, "replay": True}
            receipt = append_reviewed(db, case, state, item, now)
            if checkpoint:
                checkpoint("before-commit")
            db.commit()
        except BaseException:
            db.rollback()
            raise
        if checkpoint:
            checkpoint("after-commit")
        return {"receipt": receipt, "changes": 1, "replay": False}
