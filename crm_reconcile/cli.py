"""Run the synthetic case or inspect two local exports."""

from __future__ import annotations

import argparse
import json
import subprocess
import os
import sqlite3
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, NoReturn

from .baseline import EXAMPLE
from .comparison import Case, compare
from .inputs import Reject, read_json, require
from .journal import apply_local, draft, read_state

TRIAL_TIME = "2026-07-01T10:00:00Z"


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise Reject("invalid_arguments")


def parser() -> Parser:
    p = Parser(prog="crm-reconcile", description="Reconcile two local CRM exports. No remote writes.")
    commands = p.add_subparsers(dest="command", required=True)
    for name in ("demo", "validate", "compare", "explain", "propose", "apply-local", "replay"):
        cmd = commands.add_parser(name)
        group = cmd.add_mutually_exclusive_group()
        group.add_argument("--case", choices=["branch-move"], default="branch-move")
        if name in ("demo", "replay"):
            cmd.add_argument("--format", choices=["text", "json"], default="text")
        else:
            group.add_argument("--input", type=Path, default=EXAMPLE)
            cmd.add_argument("--format", choices=["json"], default="json")
        if name == "replay":
            cmd.add_argument("--interrupt", choices=["before-commit", "after-commit"],
                             default="after-commit")
        if name in ("compare", "explain", "propose", "apply-local"):
            cmd.add_argument("--db", type=Path, required=name == "apply-local")
        if name in ("propose", "explain"):
            lookup = cmd.add_mutually_exclusive_group(required=True)
            lookup.add_argument("--deal", help="Private source key or printed deal reference")
            lookup.add_argument("--ref", help="Only match the reference from this export")
            cmd.add_argument("--snapshot", help="Require this exact comparison fingerprint")
        if name == "propose":
            for field in ("event-id", "reviewer", "reason", "reviewed-at", "expires-at"):
                cmd.add_argument("--" + field, required=True)
            cmd.add_argument("--restore-event")
            cmd.add_argument("--output", required=True, type=Path)
        if name == "apply-local":
            cmd.add_argument("--approval", type=Path, required=True)
            cmd.add_argument("--at", help="Explicit UTC clock for a local rehearsal.")
    return p


def interrupted_worker(database: Path, stage: str) -> None:
    """Exit without SQLite cleanup in this disposable child process only."""
    def interrupt(point: str) -> None:
        if point == stage:
            os._exit(73)

    apply_local(database, Case.load(EXAMPLE), read_json(EXAMPLE / "reviewed-correction.json"),
                TRIAL_TIME, checkpoint=interrupt)


def demonstration(interrupt: str | None = None) -> dict[str, Any]:
    case = Case.load(EXAMPLE)
    request = read_json(EXAMPLE / "reviewed-correction.json")
    before = compare(case)
    with tempfile.TemporaryDirectory() as tmp:
        db = Path(tmp) / "simulation.sqlite"
        if interrupt:
            # Use the running interpreter even when its base executable is an app alias.
            # The command is constant. Only positional arguments carry the temp path and stage.
            entry = ("import sys;from pathlib import Path;sys.path.insert(0,'.');"
                     "from crm_reconcile.cli import interrupted_worker;"
                     "interrupted_worker(Path(sys.argv[1]),sys.argv[2])")
            try:
                process = subprocess.run(
                    [sys.executable, "-I", "-B", "-S", "-c", entry, str(db), interrupt],
                    cwd=Path(__file__).resolve().parents[1], stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20)
            except subprocess.TimeoutExpired as exc:
                raise Reject("worker_timeout", 5) from exc
            require(process.returncode == 73, "worker_failed", 5)
        observed = read_state(db, case)
        first = apply_local(db, case, request, TRIAL_TIME)
        retry = apply_local(db, case, request, TRIAL_TIME)
        state = read_state(db, case)
        after = compare(case, state.changes)
    expected = read_json(EXAMPLE / "expected.json")
    dollars = before["totals_cents"]["USD"]
    final = after["totals_cents"]["USD"]
    preexisting = int(interrupt == "after-commit")
    require(before["blind_pass"] and before["counts"]["source"] == expected["counts"]
            and [r["deal"] for r in before["review"]] == ["D7"]
            and dollars["raw"] == expected["raw_cents"]
            and dollars["held"] == expected["held_cents"]
            and dollars["eligible"] == expected["eligible_cents"]
            and observed.revision == preexisting and first["changes"] == 1 - preexisting
            and state.revision == 1 and state.changes == {"D7": "E"}
            and final["eligible_owners"] == expected["after_owner_cents"]
            and final["raw"] == expected["raw_cents"] and final["held"] == 0
            and after["status"] == "CLEAN" and retry["changes"] == 0
            and first["receipt"] == retry["receipt"], "unexpected_demo_result", 5)
    return {"mode": "local simulation", "case": "branch-move/1", "interruption": interrupt,
            "revision_at_reopen": observed.revision, "before": before, "correction": first,
            "after": after, "replay": retry}


def _human(data: dict[str, Any]) -> str:
    before = data["before"]
    counts = before["counts"]["source"]
    usd = before["totals_cents"]["USD"]
    result = data["after"]["totals_cents"]["USD"]
    owners = result["eligible_owners"]
    item = before["review"][0]
    receipt = data["correction"]["receipt"]
    lines = [
        "Branch move  /  invented records, local simulation",
        f"PASS    {counts['accounts']} accounts, {counts['contacts']} contacts, {counts['deals']} deals"
        f" | USD {usd['raw']//100:,} on both sides",
        f"HOLD    {item['deal']} belongs to {item['expected_branch']}, staged at {item['staged_branch']}. "
        "The contact still belongs to East.",
        f"        USD {usd['eligible']//100:,} eligible | USD {usd['held']//100:,} held",
    ]
    if data["interruption"]:
        lines.append(f"REOPEN  {data['interruption']} | revision {data['revision_at_reopen']} | "
                     f"{data['correction']['changes']} additional changes on recovery")
    lines += [
        f"FIX     {receipt['deal']} moved {receipt['before']} -> {receipt['after']} once, map revision "
        f"{item['crosswalk_revision']}",
        f"CHECK   East USD {owners['East']//100:,} | West USD {owners['West']//100:,} | USD 0 held",
        f"REPLAY  Same receipt {receipt['event_id']} | {data['replay']['changes']} additional changes",
    ]
    return "\n".join(lines)


def execute(args: argparse.Namespace) -> tuple[dict[str, Any], int]:
    if args.command in ("demo", "replay"):
        return demonstration(getattr(args, "interrupt", None)), 0
    case = Case.load(args.input)
    if args.command == "validate":
        return {"status": "VALID", "snapshot": case.signature,
                "source_counts": case.source.manifest.counts,
                "staged_counts": case.staged.manifest.counts}, 0
    if args.command == "apply-local":
        now = args.at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        return apply_local(args.db, case, read_json(args.approval), now), 0
    state = read_state(args.db, case)
    if args.command in ("propose", "explain"):
        require(args.snapshot is None or args.snapshot == case.signature, "different_snapshot", 5)
        deal = case.resolve(args.ref if args.ref is not None else args.deal,
                            reference_only=args.ref is not None)
    if args.command == "propose":
        proposal = draft(case, state, deal, args.event_id, args.reviewer, args.reason,
                         args.reviewed_at, args.expires_at, args.restore_event)
        with args.output.open("x", encoding="utf-8", newline="\n") as out:
            json.dump(proposal, out, indent=2)
            out.write("\n")
        return {"status": "DRAFT", "approved": False, "changes": 0}, 0
    result = compare(case, state.changes)
    if args.command == "explain":
        ref = case.reference("deal", deal)
        return next(r for r in result["links"] if r["deal"] == ref), 0
    return {**result, "revision": state.revision}, 3 if result["status"] == "REVIEW" else 0


def main(argv: list[str] | None = None) -> int:
    try:
        args = parser().parse_args(argv)
        payload, status = execute(args)
        print(_human(payload) if args.format == "text" else json.dumps(payload, sort_keys=True))
        return status
    except Reject as err:
        print(json.dumps({"error": err.code}), file=sys.stderr)
        return err.status
    except (OSError, sqlite3.Error, ValueError):
        print('{"error": "local_storage_or_encoding_error"}', file=sys.stderr)
        return 5
