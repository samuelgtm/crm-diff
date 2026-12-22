"""Group *reviews*, never inference. A fault record cannot override a per-deal veto."""
from __future__ import annotations

import json
import sqlite3
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, replace
from typing import Any

from .comparison import POLICY, Case, Decision, decide
from .inputs import Reject, digest, key, natural, parse_time, require, shape
from .journal import DDL, State, _state, append_reviewed, draft

MAX_GROUP = 25
REQUESTS = """CREATE TABLE IF NOT EXISTS review_requests (
    token TEXT PRIMARY KEY, snapshot TEXT NOT NULL, content TEXT NOT NULL, receipt TEXT NOT NULL
)"""


@dataclass(frozen=True, slots=True)
class Fault:
    """Independently reviewed import log. A shared domain is never a fault record."""
    ticket: str
    snapshot: str
    source: str
    observed: str
    target: str
    affected: frozenset[str]


@dataclass(frozen=True, slots=True)
class Access:
    """Trusted host state, re-read under the write lock. Never accept from a request."""
    visible: frozenset[str]
    revision: int
    evidence_revision: str
    paused: bool = False
    policy: str = POLICY
    quarantined: frozenset[str] = frozenset()
    admission: str = "UNCHECKED"

    @property
    def signature(self) -> str:
        return digest([sorted(self.visible), self.revision, self.evidence_revision, self.paused,
                       self.policy, sorted(self.quarantined), self.admission])


def audit_register(case: Case, raw: dict[str, Any], access: Access) -> Access:
    """Legacy diagnostic only. Use admit_register for a separately scoped admission decision."""
    reg = shape(raw, "schema owner workspace source target cutoff revision bindings")
    require(reg["schema"] == "site-register/1" and reg["owner"] == "territory-control",
            "register_version", 5)
    a, b = case.source.manifest, case.staged.manifest
    require((reg["workspace"], reg["source"], reg["target"], reg["cutoff"]) ==
            (a.workspace, a.source, b.source, a.cutoff), "register_scope", 5)
    key(reg["revision"])
    bindings = reg["bindings"]
    require(type(bindings) is dict and set(bindings) <= case.source.accounts.keys(), "register_scope", 5)
    require(all(key(k) and key(v) for k, v in bindings.items()), "register_binding", 5)
    require(len(set(bindings.values())) == len(bindings), "register_collision", 5)
    disputed = {d.deal_id for d in case.source.deals.values()
                if d.branch_id not in bindings or bindings[d.branch_id] != case.walk.lookup(d.branch_id).target}
    return replace(access, quarantined=access.quarantined.union(disputed),
                   evidence_revision=digest([access.evidence_revision, reg]))


@dataclass(frozen=True, slots=True)
class SiteControl:
    """The host supplies a separate steward record and current custody expectations."""
    record: dict[str, Any]
    expected_revision: str
    expected_digest: str
    export_origins: frozenset[str]
    reference_origins: frozenset[str]


def _coverage(case: Case, control: SiteControl, now: str) -> dict[str, str]:
    """Prove the population before isolating any subset of a site disagreement."""
    origins = control.export_origins, control.reference_origins
    require(all(type(group) is frozenset and group and all(key(x) for x in group)
                for group in origins) and origins[0].isdisjoint(origins[1]), "shared_origin", 5)
    ref = shape(control.record, "schema purpose owner workspace scope source target source_batch "
                "target_batch cutoff mapping_revision revision valid_from valid_until bindings population")
    require(ref["schema"] == "site-control/1" and ref["purpose"] == "territory-review"
            and ref["owner"] == "territory-control" and digest(ref) == control.expected_digest
            and key(ref["revision"]) == key(control.expected_revision), "unknown_control", 5)
    a, b = case.source.manifest, case.staged.manifest
    a.comparable(b)
    require((ref["workspace"], ref["scope"], ref["source"], ref["target"], ref["cutoff"],
             ref["source_batch"], ref["target_batch"]) ==
            (a.workspace, a.scope, a.source, b.source, a.cutoff, a.batch, b.batch)
            and natural(ref["mapping_revision"], 1) == a.mapping_revision == case.walk.revision,
            "control_scope", 5)
    require(parse_time(ref["valid_from"]) <= parse_time(a.cutoff) <= parse_time(now)
            < parse_time(ref["valid_until"]), "control_time", 5)

    population = ref["population"]
    require(type(population) is dict and population.keys() == case.source.deals.keys() == case.staged.deals.keys(),
            "unproven_population", 5)
    for deal_id, expected in population.items():
        before, after = case.source.deals[deal_id], case.staged.deals[deal_id]
        require(type(expected) is list and len(expected) == 3 and key(expected[0]) == before.branch_id
                and expected[1] == before.currency == after.currency
                and natural(expected[2]) == before.cents == after.cents, "unproven_obligation", 5)
    bindings = ref["bindings"]
    require(type(bindings) is dict and bindings.keys() <= case.source.accounts.keys()
            and all(key(k) and key(v) for k, v in bindings.items()), "control_bindings", 5)
    return dict(bindings)


def admit_register(case: Case, raw: dict[str, Any] | None, access: Access,
                   control: SiteControl | None, *, now: str) -> Access:
    """Only a host-scoped record can support review. The imported register can add vetoes."""
    all_ids = case.source.deals.keys() | case.staged.deals.keys()
    try:
        if not isinstance(control, SiteControl) or raw is None:
            raise Reject("missing_register", 5)
        bindings = _coverage(case, control, now)
        audited = audit_register(case, raw, access)
        require(raw["revision"] == control.expected_revision, "stale_register", 5)
    except (ValueError, TypeError, RecursionError):
        return replace(access, quarantined=access.quarantined.union(all_ids), admission="HOLD",
                       evidence_revision=digest([access.evidence_revision, "unproven", case.signature]))

    # A wrong or missing binding quarantines every deal on that branch. If either
    # side claims a second branch's target, neither claimant may be promoted.
    disputed = set()
    claimants: dict[str, set[str]] = defaultdict(set)
    for branch in case.source.accounts:
        expected = bindings.get(branch)
        mapped = case.walk.lookup(branch).target
        supplied = raw["bindings"].get(branch)
        if expected is None or expected not in case.staged.accounts or expected != mapped or expected != supplied:
            disputed.add(branch)
        for target in (expected, mapped, supplied):
            if target is not None:
                claimants[target].add(branch)
    for group in claimants.values():
        if len(group) > 1:
            disputed.update(group)
    held = audited.quarantined.union(d.deal_id for d in case.source.deals.values() if d.branch_id in disputed)
    proof = digest([audited.evidence_revision, control.expected_revision, control.expected_digest,
                    sorted(control.export_origins), sorted(control.reference_origins), case.signature])
    return replace(audited, quarantined=held, evidence_revision=proof,
                   admission="SITE_DISPUTE" if held else "READY_FOR_REVIEW")


@dataclass(frozen=True, slots=True)
class Unit:
    members: tuple[Decision, ...]
    ticket: str | None
    oldest: str
    cents: int
    token: str


def queue(case: Case, state: State, access: Access, faults: Iterable[Fault] = (),
          *, oldest_first: bool = False, include_matches: bool = False) -> list[Unit]:
    """Priority within currency. Never compare unconverted cents across currencies."""
    known: dict[str, list[Fault]] = defaultdict(list)
    for fault in faults:
        key(fault.ticket)
        if fault.snapshot == case.signature:
            for deal in fault.affected:
                known[deal].append(fault)

    buckets: dict[tuple[str, ...], list[Decision]] = defaultdict(list)
    for d in decide(case, state.changes):
        if d.deal_id in access.quarantined:
            d = replace(d, reason="AUTHORITY_CONFLICT", expected=None)
        if d.deal_id not in access.visible or (d.reason == "MATCH" and not include_matches):
            continue
        bucket: tuple[str, ...] = ("single", d.deal_id)
        logs = known.get(d.deal_id)
        if d.reason == "BRANCH_MISMATCH" and logs and len(logs) == 1:
            fault = logs[0]
            if ((case.source.deals[d.deal_id].branch_id, d.observed, d.expected)
                    == (fault.source, fault.observed, fault.target)):
                bucket = ("fault", fault.ticket, fault.source, fault.observed, fault.target, d.currency)
        buckets[bucket].append(d)

    def opened(row: Decision) -> str:
        deal = case.source.deals.get(row.deal_id) or case.staged.deals[row.deal_id]
        return deal.opened_on

    units = []
    for group, rows in buckets.items():
        ordered = sorted(rows, key=lambda d: (opened(d), d.deal_id))
        for start in range(0, len(ordered), MAX_GROUP):
            members = tuple(ordered[start:start + MAX_GROUP])
            witness = digest([case.signature, state.revision, access.signature, group,
                              [asdict(m) for m in members]])
            units.append(Unit(members, group[1] if group[0] == "fault" else None,
                              opened(members[0]), sum(m.open_cents for m in members), witness))
    if oldest_first:
        return sorted(units, key=lambda u: (u.oldest, u.members[0].currency, -u.cents, u.members[0].deal_id))
    return sorted(units, key=lambda u: (u.members[0].currency, -u.cents, u.oldest, u.members[0].deal_id))


def start(db: sqlite3.Connection) -> None:
    """Dedicated review file. Call in a transaction, before writing any operator state."""
    require(db.in_transaction, "transaction_required", 5)
    db.execute(DDL)
    db.execute(REQUESTS)


def status(db: sqlite3.Connection, case: Case) -> State:
    return _state(db, case)


def preview(case: Case, state: State, unit: Unit, access: Access, *, reviewer: str,
            at: str, expires: str, restore: bool = False) -> dict[str, Any]:
    """Only the exact shown, currently permitted members can later be applied."""
    require(not access.paused and access.policy == POLICY, "review_paused", 5)
    require(all(d.deal_id in access.visible - access.quarantined for d in unit.members), "denied", 5)
    require(0 < len(unit.members) <= MAX_GROUP and type(restore) is bool, "invalid_group", 5)
    require(parse_time(at) < parse_time(expires), "invalid_approval_window")
    proposals = []
    for d in unit.members:
        last = state.last.get(d.deal_id)
        require((not restore and d.reason == "BRANCH_MISMATCH") or
                (restore and d.reason == "MATCH" and last is not None and last["action"] == "correct"),
                "requires_source_review", 5)
        proposals.append({"deal": d.deal_id, "from": d.observed,
                          "to": last["from_branch"] if restore and last else d.expected,
                          "restores": last["event_id"] if restore and last else None})
    return {
        "schema": "group-review/1", "reviewer": key(reviewer), "unit": unit.token,
        "snapshot": case.signature, "mapping": case.walk.signature, "policy": POLICY,
        "access": access.signature, "evidence": access.evidence_revision,
        "expected_revision": state.revision, "at": at, "expires": expires,
        "ticket": unit.ticket, "restore": restore, "proposals": proposals,
    }


def commit(db: sqlite3.Connection, case: Case, request: dict[str, Any], *, approved: bool,
           reviewer: str, now: str, current_access: Callable[[], Access],
           faults: Iterable[Fault] = (), checkpoint: Callable[[int], None] | None = None) -> dict[str, Any]:
    """The caller owns BEGIN IMMEDIATE, rollback on exception, and commit of operator records."""
    require(db.in_transaction, "transaction_required", 5)
    require(approved is True, "approval_required", 5)
    require(type(request) is dict and request.get("schema") == "group-review/1", "wrong_review_version")
    access = current_access()
    require(request.get("reviewer") == key(reviewer), "wrong_reviewer", 5)
    require(not access.paused and access.policy == POLICY, "review_paused", 5)
    require(request.get("snapshot") == case.signature and request.get("access") == access.signature,
            "stale_scope_or_evidence", 5)
    token = digest(request)
    existing = db.execute("SELECT snapshot, content, receipt FROM review_requests WHERE token=?", (token,)).fetchone()
    if existing:
        require(existing[0] == case.signature and digest(json.loads(existing[1])) == token, "inconsistent_history", 5)
        receipt = json.loads(existing[2])
        require(receipt["token"] == token and receipt["checksum"] == digest(receipt["effects"]),
                "inconsistent_history", 5)
        return dict(receipt=receipt, changes=0, replay=True)

    state = status(db, case)
    require(request.get("expected_revision") == state.revision, "stale_revision", 5)
    candidates = queue(case, state, access, faults, include_matches=True)
    units = [u for u in candidates if request.get("unit") == u.token]
    require(len(units) == 1, "stale_membership", 5)
    expected = preview(case, state, units[0], access, reviewer=reviewer, at=request.get("at", ""),
                       expires=request.get("expires", ""), restore=request.get("restore", False))
    require(digest(expected) == token, "changed_proposal", 5)
    receipts = []
    for position, row in enumerate(expected["proposals"]):
        item = draft(case, state, row["deal"], f"edit-{token[:40]}-{position}", reviewer,
                     "Restore the reviewed link" if row["restores"] else "Reconcile branch key and contact",
                     request["at"], request["expires"], restore=row["restores"])
        require((item["from_branch"], item["to_branch"]) == (row["from"], row["to"]), "changed_proposal", 5)
        item["approved"] = True
        # Recheck the host's live authority at each journal append, including members of a group.
        current = current_access()
        require(current.signature == access.signature and item["deal"] in current.visible
                and item["deal"] not in current.quarantined, "stale_scope_or_evidence", 5)
        receipts.append(append_reviewed(db, case, state, item, now))
        if checkpoint:
            checkpoint(position)
        state = State(state.revision + 1, {**state.changes, item["deal"]: item["to_branch"]},
                      {**state.last, item["deal"]: item})
    receipt = dict(schema="group-receipt/1", token=token, effects=receipts, checksum=digest(receipts))
    db.execute("INSERT INTO review_requests VALUES (?,?,?,?)", (token, case.signature, json.dumps(request),
                                                               json.dumps(receipt)))
    return dict(receipt=receipt, changes=len(receipts), replay=False)
