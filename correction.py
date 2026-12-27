"""Reconstruct a fictional seat correction from two disputed site records."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from revisions import Reject, digest, emit, instant, key, read_json, require, shape, typed


def observations(source):
    """Check the narrow input contract without treating either claim as a successor."""
    shape(source, "schema scope deal_id records")
    rows = source["records"]
    require(type(rows) is list and 1 <= len(rows) <= 3, "records")
    prior = rows[0]
    packet = emit(dict(source, records=[prior]))
    require(not packet["quarantine"] and prior["predicate"] == "seats"
            and prior["valid_to"] is None, "prior")
    for row in rows[1:]:
        shape(row, "id cut_id candidates predicate value valid_from valid_to observed_at supersedes")
        require(row["predicate"] == "seats" and row["supersedes"] is None, "claim")
        typed(packet["scope"], "seats", row["value"])
        choices = row["candidates"]
        require(type(choices) is list and len(choices) == 2
                and len(set(map(key, choices))) == 2 and source["deal_id"] in choices, "candidates")
        require(prior["observed_at"] < instant(row["observed_at"])
                and prior["valid_from"] <= instant(row["valid_from"])
                and row["valid_from"] < instant(row["valid_to"]), "claim_interval")
    for field in ("id", "cut_id"):
        require(len({key(r[field]) for r in rows}) == len(rows), "duplicate_source")
    if len(rows) == 3:
        a, b = rows[1:]
        require(set(a["candidates"]) == set(b["candidates"])
                and a["valid_from"] == b["valid_from"] and a["valid_to"] == b["valid_to"],
                "different_dispute")
    return rows


def corrected_source(source, decision):
    """Construct a separate two-revision history. Preserve the disputed rows verbatim."""
    prior, a, b = source["records"]
    shape(decision, "id reviewer observed_at reason links source_sha256")
    require(key(decision["id"]) not in (prior["id"], a["id"], b["id"]), "decision_id")
    # The decision ID also becomes the cut ID of the derived revision.
    require(decision["id"] not in (prior["cut_id"], a["cut_id"], b["cut_id"]), "decision_cut")
    key(decision["reviewer"])
    reason = decision["reason"]
    require(type(reason) is str and reason.strip() and reason.isprintable() and len(reason) <= 240,
            "decision_reason")
    require(instant(decision["observed_at"]) > max(a["observed_at"], b["observed_at"]), "decision_time")
    require(decision["source_sha256"] == digest(source), "stale_decision")
    links = decision["links"]
    require(type(links) is dict and set(links) == {a["id"], b["id"]}
            and set(map(key, links.values())) == set(a["candidates"]), "not_one_to_one")
    chosen = a if links[a["id"]] == source["deal_id"] else b
    # The steward's assertion first became available at review, never at source arrival.
    revision = dict(chosen, id=decision["id"], cut_id=decision["id"], candidates=[source["deal_id"]],
                    observed_at=decision["observed_at"], supersedes=prior["id"])
    return chosen["id"], dict(source, records=[prior, revision])


def review(case, valid_at, known_at):
    shape(case, "source decision")
    source, decision = case["source"], case["decision"]
    prior, *claims = observations(source)
    result = dict(schema="seat-correction/1", state="HOLD", reason="INCOMPLETE_EVIDENCE",
                  valid_at=instant(valid_at), known_at=instant(known_at), deal_id=source["deal_id"],
                  scope=source["scope"], selected_id=None, seats=None, authority="none",
                  external_actions=0, prior=None, observations=[], decision=None, correction=None)
    if prior["observed_at"] > known_at:
        return result
    result["prior"] = prior
    visible = [r for r in claims if r["observed_at"] <= known_at]
    result["observations"] = visible
    if decision is not None and instant(decision["observed_at"]) > known_at:
        decision = None
    if len(visible) != 2:
        require(decision is None, "decision_without_evidence")
        return result
    if not visible[0]["valid_from"] <= valid_at < visible[0]["valid_to"]:
        return dict(result, reason="OUTSIDE_DISPUTE")
    if decision is None:
        return dict(result, reason="UNRESOLVED_LINK", source_sha256=digest(source))
    selected, resolved = corrected_source(source, decision)
    packet = emit(resolved)
    require(not packet["quarantine"], "unresolved_correction")
    revision = packet["revisions"][-1]
    return dict(result, state="REVIEW", reason="STEWARD_LINKED", selected_id=selected,
                decision=decision, correction=revision, seats=revision["value"])


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("case", type=Path)
    parser.add_argument("--valid-at", required=True, help="effective UTC second")
    parser.add_argument("--known-at", required=True, help="last recorded UTC second to include")
    args = parser.parse_args()
    try:
        require(args.case.is_file() and args.case.stat().st_size <= 65536, "case_file")
        result = review(read_json(args.case), args.valid_at, args.known_at)
    except (ValueError, TypeError, OSError, KeyError, RecursionError, OverflowError) as exc:
        reason = exc.code if isinstance(exc, Reject) else "check_case"
        print(json.dumps(dict(state="INVALID", reason=reason, authority="none", external_actions=0)))
        return 2
    print(json.dumps(result, indent=2))
    return 3 if result["state"] == "HOLD" else 0


if __name__ == "__main__":
    raise SystemExit(main())
