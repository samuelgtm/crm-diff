"""Reconcile financial control totals independently from relationship decisions."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from .identity import Crosswalk, domain_counts
from .inputs import Deal, Snapshot, digest, load_pair, require

POLICY = "branch-policy/1"
INSTRUCTIONS = {
    "BRANCH_MISMATCH": "Verify the approved branch key and contact before moving this deal.",
    "MISSING_STAGED": "Reconcile the missing record. Do not infer a win or loss.",
    "MISSING_SOURCE": "Check whether the destination added an out-of-scope record.",
    "CONTACT_CONFLICT": "Reconcile the primary contact at both branches.",
    "CONTACT_CHANGED": "Verify the contact assignment independently.",
    "DEAL_CHANGED": "Review amount, currency, stage and business date together.",
    "PARENT_CONFLICT": "Check parent membership independently of the branch.",
    "OWNER_CONFLICT": "Confirm the effective owner for this branch.",
    "UNKNOWN_TARGET": "Check that the approved target exists in the export.",
}


@dataclass(frozen=True, slots=True)
class Case:
    source: Snapshot
    staged: Snapshot
    walk: Crosswalk
    signature: str

    @classmethod
    def load(cls, root: Path) -> Case:
        a, b = load_pair(root)
        walk = Crosswalk.load(root / "crosswalk.json", a, b)
        evidence = [a.fingerprint(), b.fingerprint(), walk.signature, POLICY]
        prepared = root / "preparation.json"
        if prepared.exists():
            from .inputs import read_json, shape
            receipt = shape(read_json(prepared), "schema map_revision map_digest roster_digest")
            require(receipt["schema"] == "preparation/1", "preparation_version")
            evidence.append(digest(receipt))
        return cls(a, b, walk, digest(evidence))

    def reference(self, kind: str, value: str | None) -> str | None:
        if value is None:
            return None
        allowed = {"deal": {"D7", "D8"}, "branch": {"E", "W", "Q"},
                   "owner": {"East", "West", "Central"}}
        if self.source.manifest.workspace == "north-demo" and value in allowed.get(kind, set()):
            return value
        # A deal reference belongs to one normalized import. A changed population,
        # map, cutoff or amount must never open last week's case by accident.
        scope = self.signature if kind == "deal" else self.source.manifest.workspace
        return kind + "-" + digest([scope, kind, value])[:16]

    def resolve(self, identifier: str, *, reference_only: bool = False) -> str:
        """Return the local key for exactly one matching reference, never the raw key in output."""
        candidates = self.source.deals.keys() | self.staged.deals.keys()
        found = {k for k in candidates if self.reference("deal", k) == identifier}
        if not reference_only and identifier in candidates:
            found.add(identifier)
        require(len(found) == 1, "unknown_deal" if not found else "ambiguous_reference")
        return found.pop()

    def with_staged(self, changes: dict[str, str]) -> Snapshot:
        require(all(k in self.staged.deals and v in self.staged.accounts for k, v in changes.items()),
                "invalid_correction_target", 5)
        deals = dict(self.staged.deals)
        for k, v in changes.items():
            deals[k] = replace(deals[k], branch_id=v)
        return replace(self.staged, deals=deals)


@dataclass(frozen=True, slots=True)
class Decision:
    deal_id: str
    expected: str | None
    observed: str | None
    reason: str
    suggestions: tuple[str, ...]
    open_cents: int
    currency: str

    def public(self, case: Case) -> dict[str, Any]:
        ref = case.reference("deal", self.deal_id)
        why = INSTRUCTIONS.get(self.reason, "Obtain a unique, approved branch mapping at the cutoff.")
        return {
            "schema": "link-review/1", "deal": ref,
            "source_branch": case.reference("branch", case.source.deals[self.deal_id].branch_id)
            if self.deal_id in case.source.deals else None,
            "expected_branch": case.reference("branch", self.expected),
            "staged_branch": case.reference("branch", self.observed),
            "reason": self.reason, "crosswalk_revision": case.walk.revision,
            "evidence": [f"source/{ref}", f"staged/{ref}", f"map/{case.walk.revision}"],
            "suggestions": list(self.suggestions),
            "state": "ELIGIBLE" if self.reason == "MATCH" else "HOLD",
            "exposure_cents": self.open_cents if self.reason != "MATCH" else 0,
            "currency": self.currency,
            "next": "No relationship review needed." if self.reason == "MATCH" else why,
        }


def disposition(case: Case, before: Deal | None, after: Deal | None,
                domains: Counter[str]) -> Decision:
    item = after or before
    if item is None:
        raise ValueError("missing_record")
    observed = after.branch_id if after else None
    value = item.cents if item.stage == "open" else 0
    if before is None or after is None:
        return Decision(item.deal_id, None, observed, "MISSING_SOURCE" if not before else "MISSING_STAGED",
                        (), value, item.currency)
    source = case.source
    staged = case.staged
    branch = source.accounts[before.branch_id]
    count = domains[branch.domain.strip().casefold()]
    hints = ("DOMAIN_COLLISION",) if count > 1 else ("DOMAIN_AVAILABLE",) if count else ()
    resolution = case.walk.lookup(before.branch_id)
    expected = resolution.target
    if expected is None:
        reason = resolution.reason
    elif expected not in staged.accounts:
        reason = "UNKNOWN_TARGET"
    elif branch.parent_id != staged.accounts[expected].parent_id:
        reason = "PARENT_CONFLICT"
    elif branch.owner != staged.accounts[expected].owner:
        reason = "OWNER_CONFLICT"
    elif before.contact_id != after.contact_id:
        reason = "CONTACT_CHANGED"
    elif (source.contacts[before.contact_id].branch_id != before.branch_id or
          staged.contacts[after.contact_id].branch_id != expected):
        reason = "CONTACT_CONFLICT"
    elif (before.cents, before.currency, before.stage, before.opened_on) != (
            after.cents, after.currency, after.stage, after.opened_on):
        reason = "DEAL_CHANGED"
    elif expected != observed:
        reason = "BRANCH_MISMATCH"
    else:
        reason = "MATCH"
    return Decision(item.deal_id, expected, observed, reason, hints, value, item.currency)


def decide(case: Case, changes: dict[str, str] | None = None) -> list[Decision]:
    staged = case.with_staged(changes or {})
    domains = domain_counts(staged)
    return [disposition(case, case.source.deals.get(k), staged.deals.get(k), domains)
            for k in sorted(case.source.deals.keys() | staged.deals.keys())]


def _totals(records: Snapshot) -> dict[str, int]:
    amounts: Counter[str] = Counter()
    for row in records.deals.values():
        if row.stage == "open":
            amounts[row.currency] += row.cents
    return dict(sorted(amounts.items()))


def population_issues(case: Case) -> list[dict[str, str | None]]:
    """Inspect parent and contact records even if no deal currently refers to them."""
    issues = []
    a, b = case.source, case.staged
    covered = set()
    for identifier, branch in sorted(a.accounts.items()):
        match = case.walk.lookup(identifier)
        target = match.target
        if target:
            covered.add(target)
        if not target:
            reason = match.reason
        elif target not in b.accounts:
            reason = "UNKNOWN_TARGET"
        elif branch.parent_id != b.accounts[target].parent_id:
            reason = "PARENT_CONFLICT"
        elif branch.owner != b.accounts[target].owner:
            reason = "OWNER_CONFLICT"
        else:
            continue
        issues.append({"ref": case.reference("branch", identifier), "reason": reason})
    for extra in sorted(set(b.accounts) - covered):
        issues.append({"ref": case.reference("branch", extra), "reason": "UNMAPPED_TARGET"})
    for identifier in sorted(a.contacts.keys() | b.contacts.keys()):
        before, after = a.contacts.get(identifier), b.contacts.get(identifier)
        if not before or not after or case.walk.lookup(before.branch_id).target != after.branch_id:
            issues.append({"ref": case.reference("person", identifier), "reason": "CONTACT_CONFLICT"})
    return issues


def compare(case: Case, changes: dict[str, str] | None = None) -> dict[str, Any]:
    staged = case.with_staged(changes or {})
    source, target = _totals(case.source), _totals(staged)
    review, entries = [], []
    held: Counter[str] = Counter()
    missing: Counter[str] = Counter()
    owners: dict[str, Counter[str]] = defaultdict(Counter)
    naive: dict[str, Counter[str]] = defaultdict(Counter)
    for decision in decide(case, changes):
        item = decision.public(case)
        entries.append(item)
        if decision.reason != "MATCH":
            review.append(item)
        if decision.reason == "MISSING_STAGED":
            missing[decision.currency] += decision.open_cents
            continue
        deal = staged.deals[decision.deal_id]
        if deal.stage != "open":
            continue
        unit = deal.currency
        owner = str(case.reference("owner", staged.accounts[deal.branch_id].owner))
        naive[unit][owner] += deal.cents
        if decision.reason == "MATCH":
            owners[unit][owner] += deal.cents
        else:
            held[unit] += deal.cents
    totals = {}
    for c in sorted(set(source) | set(target)):
        raw, eligible = target.get(c, 0), sum(owners[c].values())
        require(raw == eligible + held[c], "broken_balance", 5)
        totals[c] = {
            "source": source.get(c, 0), "raw": raw, "eligible": eligible,
            "held": held[c], "unexplained_missing": missing[c],
            "naive_owners": dict(naive[c]), "eligible_owners": dict(owners[c]),
            "residual": raw - eligible - held[c],
        }
    agree = case.source.manifest.counts == staged.manifest.counts and source == target
    issues = population_issues(case)
    return {"schema": "comparison/1", "snapshot": case.signature, "policy": POLICY,
            "population_issues": issues,
            "status": "REVIEW" if review or issues or not agree else "CLEAN", "blind_pass": agree,
            "counts": {"source": case.source.manifest.counts, "staged": staged.manifest.counts},
            "totals_cents": totals, "review": review, "links": entries}
