"""Branch authority is explicit, scoped, dated and one-to-one."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from .inputs import (
    Snapshot, digest, key, natural, parse_time, read_json, require, shape,
)


@dataclass(frozen=True, order=True, slots=True)
class Mapping:
    external_id: str
    branch_id: str
    approved: bool
    valid_from: str
    valid_until: str

    @classmethod
    def parse(cls, raw: Any) -> Mapping:
        item = shape(raw, "external_id branch_id approved valid_from valid_until")
        require(type(item["approved"]) is bool, "invalid_approval_flag")
        require(parse_time(item["valid_from"]) < parse_time(item["valid_until"]), "invalid_interval")
        return cls(key(item["external_id"]), key(item["branch_id"]), item["approved"],
                   item["valid_from"], item["valid_until"])


@dataclass(frozen=True, slots=True)
class Resolution:
    target: str | None
    reason: str


def resolve(rows: tuple[Mapping, ...], cutoff: str) -> dict[str, Resolution]:
    """Input is already validated and scoped. Intervals are half-open UTC."""
    by_source: dict[str, list[Mapping]] = defaultdict(list)
    incoming: dict[str, set[str]] = defaultdict(set)
    for row in rows:
        by_source[row.external_id].append(row)
        if row.approved and row.valid_from <= cutoff < row.valid_until:
            incoming[row.branch_id].add(row.external_id)
    result: dict[str, Resolution] = {}
    for external, choices in by_source.items():
        valid = [c for c in choices if c.valid_from <= cutoff < c.valid_until]
        approved = [c for c in valid if c.approved]
        if not valid:
            match = Resolution(None, "MAP_EXPIRED_OR_FUTURE")
        elif not approved:
            match = Resolution(None, "MAP_UNAPPROVED")
        elif len(approved) != 1:
            match = Resolution(None, "MAP_AMBIGUOUS")
        elif len(incoming[approved[0].branch_id]) != 1:
            match = Resolution(None, "MERGE_UNSUPPORTED")
        else:
            match = Resolution(approved[0].branch_id, "APPROVED")
        result[external] = match
    return result


@dataclass(frozen=True, slots=True)
class Crosswalk:
    revision: int
    signature: str
    entries: dict[str, Resolution]

    def lookup(self, external: str) -> Resolution:
        return self.entries.get(external, Resolution(None, "MAP_MISSING"))

    @classmethod
    def load(cls, path: Path, a: Snapshot, b: Snapshot) -> Crosswalk:
        a.manifest.comparable(b.manifest)
        raw = shape(read_json(path), "schema workspace source target revision mappings")
        require(raw["schema"] == "branch-map/1", "unknown_map_version")
        require((raw["workspace"], raw["source"], raw["target"]) ==
                (a.manifest.workspace, a.manifest.source, b.manifest.source), "wrong_map_scope", 5)
        require(natural(raw["revision"], 1) == a.manifest.mapping_revision, "stale_map", 5)
        require(type(raw["mappings"]) is list, "invalid_mappings")
        rows = tuple(sorted(Mapping.parse(item) for item in raw["mappings"]))
        raw["mappings"] = [asdict(m) for m in rows]
        return cls(raw["revision"], digest(raw), resolve(rows, a.manifest.cutoff))


def domain_counts(snapshot: Snapshot) -> Counter[str]:
    return Counter(b.domain.strip().casefold() for b in snapshot.accounts.values() if b.domain.strip())
