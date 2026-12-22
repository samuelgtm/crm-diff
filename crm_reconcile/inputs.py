"""Strict, offline ingestion. Diagnostics are codes and positions, never field values."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import unicodedata
from dataclasses import asdict, dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, TypeVar

TABLES = {
    "accounts": ("branch_id", "parent_id", "company", "domain", "owner", "postal_code"),
    "contacts": ("contact_id", "branch_id"),
    "deals": ("deal_id", "branch_id", "contact_id", "amount", "currency", "stage", "opened_on"),
}
ALIASES = {
    "company": ("company name", "account name", "organization name"),
    "postal_code": ("zip code", "zip", "postcode"),
    "branch_id": ("location id",),
    "contact_id": ("person id",),
    "deal_id": ("opportunity id",),
    "amount": ("open amount",),
    "opened_on": ("open date",),
}
CURRENCIES = frozenset({"USD", "CAD", "EUR", "GBP"})
SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
MAX_BYTES = 64 * 1024 * 1024


class Reject(ValueError):
    """Only static, public diagnostic codes may leave the validation layer."""

    def __init__(self, code: str, status: int = 2) -> None:
        super().__init__(code)
        self.code, self.status = code, status


def require(ok: bool, code: str, status: int = 2) -> None:
    if not ok:
        raise Reject(code, status)


def key(value: Any) -> str:
    require(type(value) is str and SAFE_ID.fullmatch(value) is not None, "invalid_identifier")
    return str(value)


def natural(value: Any, minimum: int = 0) -> int:
    require(type(value) is int and minimum <= value <= 2**53 - 1, "invalid_integer")
    return int(value)


def shape(obj: Any, fields: str) -> dict[str, Any]:
    require(type(obj) is dict and set(obj) == set(fields.split()), "invalid_shape")
    return dict(obj)


def parse_time(value: Any) -> datetime:
    require(type(value) is str and bool(re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", value)),
            "invalid_utc_time")
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        raise Reject("invalid_utc_time") from None


def business_date(value: str, cutoff: str) -> str:
    try:
        day = date.fromisoformat(value)
    except ValueError:
        raise Reject("invalid_business_date") from None
    require(value == day.isoformat() and value <= cutoff[:10], "invalid_business_date")
    return value


def money(value: str, currency: str) -> int:
    require(currency in CURRENCIES, "unsupported_currency")
    require(bool(re.fullmatch(r"[0-9]{1,12}(?:\.[0-9]{1,2})?", value)), "invalid_amount")
    whole, _, fraction = value.partition(".")
    return int(whole) * 100 + int(fraction.ljust(2, "0"))


def digest(value: Any) -> str:
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def _text(path: Path) -> str:
    try:
        with path.open("rb") as f:
            data = f.read(MAX_BYTES + 1)
        require(len(data) <= MAX_BYTES and b"\0" not in data, "invalid_file")
        return data.decode("utf-8-sig")
    except (OSError, UnicodeError):
        raise Reject("unreadable_input") from None


def _object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    obj = dict(pairs)
    require(len(obj) == len(pairs), "duplicate_json_key")
    return obj


def read_json(path: Path) -> dict[str, Any]:
    def reject_number(_: str) -> None:
        raise Reject("nonfinite_number")

    try:
        value = json.loads(_text(path), object_pairs_hook=_object, parse_constant=reject_number)
    except Reject:
        raise
    except (ValueError, RecursionError):
        raise Reject("invalid_json") from None
    require(type(value) is dict, "invalid_shape")
    return dict(value)


@dataclass(frozen=True, slots=True)
class Header:
    field: str
    column: int  # one-based
    source: str
    rule: str


def normalize(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).casefold().replace("_", " ").split())


def headers(columns: list[str], required: tuple[str, ...]) -> tuple[Header, ...]:
    labels = [normalize(s) for s in columns]
    require(bool(columns) and "" not in labels, "empty_header")
    require(len(set(labels)) == len(columns), "duplicate_header")
    result: list[Header] = []
    for field in required:
        exact = [i for i, x in enumerate(labels) if x == normalize(field)]
        matches = exact or [i for i, x in enumerate(labels) if x in ALIASES.get(field, ())]
        require(bool(matches), "missing_header")
        require(len(matches) == 1, "ambiguous_header")
        idx = matches[0]
        result.append(Header(field, idx + 1, columns[idx], "canonical" if exact else "alias"))
    require(len({h.column for h in result}) == len(result), "shared_column")
    return tuple(result)


def check_quotes(text: str) -> None:
    # csv.reader(strict=True) still accepts quotes embedded in an unquoted field.
    inside = False
    start = True
    i = 0
    while i < len(text):
        c = text[i]
        if c == '"':
            if inside and i + 1 < len(text) and text[i + 1] == '"':
                i += 1
            elif inside:
                inside = False
                require(i + 1 == len(text) or text[i + 1] in ",\r\n", "bad_quoting")
            else:
                require(start, "bad_quoting")
                inside = True
            start = False
        elif not inside:
            start = c in ",\r\n"
        i += 1
    require(not inside, "bad_quoting")


def csv_rows(path: Path, table: str) -> tuple[tuple[Header, ...], list[dict[str, str]]]:
    raw = _text(path)
    check_quotes(raw)
    reader = csv.reader(io.StringIO(raw, newline=""), strict=True)
    try:
        first = next(reader, [])
        mapping = headers(first, TABLES[table])
        out = []
        for row in reader:
            require(len(row) == len(first), "wrong_column_count")
            out.append({h.field: row[h.column - 1] for h in mapping})
    except csv.Error:
        raise Reject("malformed_csv") from None
    return mapping, out


@dataclass(frozen=True, slots=True)
class Manifest:
    workspace: str
    source: str
    batch: str
    cutoff: str
    scope: str
    mapping_revision: int
    counts: dict[str, int]
    pages: int

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> Manifest:
        shape(data, "schema workspace source batch cutoff timezone currency_scale scope "
                    "population pages counts mapping_revision")
        require(data["schema"] == "snapshot/1", "unknown_snapshot_version")
        require(data["timezone"] == "UTC", "unsupported_timezone")
        require(natural(data["currency_scale"]) == 2, "unsupported_scale")
        require(data["population"] == "full", "incomplete_population", 4)
        parse_time(data["cutoff"])
        pages = shape(data["pages"], "expected received complete")
        total = natural(pages["expected"], 1)
        require(pages["complete"] is True and natural(pages["received"]) == total,
                "incomplete_pages", 4)
        counts = shape(data["counts"], "accounts contacts deals")
        return cls(key(data["workspace"]), key(data["source"]), key(data["batch"]),
                   data["cutoff"], key(data["scope"]), natural(data["mapping_revision"], 1),
                   {k: natural(v) for k, v in counts.items()}, total)

    def comparable(self, other: Manifest) -> None:
        require(self.workspace == other.workspace and self.cutoff == other.cutoff and
                self.scope == other.scope and self.mapping_revision == other.mapping_revision,
                "incomparable_snapshots", 4)
        require(self.source != other.source, "expected_distinct_systems")


@dataclass(frozen=True, slots=True)
class Branch:
    branch_id: str
    parent_id: str
    company: str
    domain: str
    owner: str
    postal_code: str


@dataclass(frozen=True, slots=True)
class Contact:
    contact_id: str
    branch_id: str


@dataclass(frozen=True, slots=True)
class Deal:
    deal_id: str
    branch_id: str
    contact_id: str
    cents: int
    currency: str
    stage: str
    opened_on: str


@dataclass(frozen=True, slots=True)
class Snapshot:
    manifest: Manifest
    accounts: dict[str, Branch]
    contacts: dict[str, Contact]
    deals: dict[str, Deal]
    mapping: dict[str, tuple[Header, ...]]

    def fingerprint(self) -> str:
        # File and column order are transport details. Preserve the mapping separately.
        return digest([asdict(self.manifest), *[
            {k: asdict(v) for k, v in rows.items()}
            for rows in (self.accounts, self.contacts, self.deals)
        ]])

    def external_key(self, kind: str, identifier: str) -> tuple[str, str, str, str]:
        require(kind in TABLES, "unknown_object_type")
        return self.manifest.workspace, self.manifest.source, kind, key(identifier)


T = TypeVar("T")


def _insert(rows: dict[str, T], identifier: str, item: T) -> None:
    require(identifier not in rows, "duplicate_identity")
    rows[identifier] = item


def load_snapshot(folder: Path) -> Snapshot:
    manifest = Manifest.from_json(read_json(folder / "manifest.json"))
    mapping: dict[str, tuple[Header, ...]] = {}
    accounts: dict[str, Branch] = {}
    contacts: dict[str, Contact] = {}
    deals: dict[str, Deal] = {}
    for table in TABLES:
        mapping[table], rows = csv_rows(folder / f"{table}.csv", table)
        require(len(rows) == manifest.counts[table], "count_mismatch", 4)
        for row in rows:
            branch = key(row["branch_id"])
            if table == "accounts":
                require(bool(row["company"].strip()), "missing_company")
                parent = key(row["parent_id"])
                require(branch != parent, "parent_is_branch")
                _insert(accounts, branch, Branch(branch, parent, row["company"], row["domain"],
                                                 key(row["owner"]), row["postal_code"]))
                continue
            require(branch in accounts, "missing_branch", 4)
            contact = key(row["contact_id"])
            if table == "contacts":
                _insert(contacts, contact, Contact(contact, branch))
                continue
            require(contact in contacts, "missing_contact", 4)
            deal = key(row["deal_id"])
            require(row["stage"] in {"open", "won", "lost"}, "unknown_stage")
            _insert(deals, deal, Deal(deal, branch, contact, money(row["amount"], row["currency"]),
                                      row["currency"], row["stage"],
                                      business_date(row["opened_on"], manifest.cutoff)))
    return Snapshot(manifest, accounts, contacts, deals, mapping)


def load_pair(root: Path) -> tuple[Snapshot, Snapshot]:
    source, staged = (load_snapshot(root / side) for side in ("source", "staged"))
    source.manifest.comparable(staged.manifest)
    return source, staged
