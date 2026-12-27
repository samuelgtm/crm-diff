"""Check the disputed seat count and optionally replay its history in Approval Graph."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from correction import Reject, corrected_source, digest, emit, read_json, review

CASE = read_json(ROOT / "examples/correction.json")
VALID = "2027-04-05T00:00:00Z"
EARLY = "2027-04-07T14:59:59Z"
LATE = "2027-04-07T15:00:00Z"


def cli(path, known, status):
    run = subprocess.run([sys.executable, "-I", "-B", "-S", str(ROOT / "correction.py"), str(path),
                          "--valid-at", VALID, "--known-at", known], capture_output=True)
    assert run.returncode == status and not run.stderr, run
    data = json.loads(run.stdout)
    assert data["authority"] == "none" and data["external_actions"] == 0
    return run.stdout


def check_replay():
    original = deepcopy(CASE)
    source, decision = CASE["source"], CASE["decision"]
    prior, a, b = source["records"]
    assert emit(source)["quarantine"] == [dict(record=i, reason="UNRESOLVED_LINK") for i in (2, 3)]
    early = review(CASE, VALID, EARLY)
    assert early["state"] == "HOLD" and early["reason"] == "UNRESOLVED_LINK"
    assert early["decision"] is early["correction"] is early["seats"] is early["selected_id"] is None
    assert early["source_sha256"] == digest(source) == decision["source_sha256"]
    assert early["prior"] == prior and early["observations"] == [a, b]
    partial = dict(source=dict(source, records=[prior, a]), decision=None)
    incomplete = review(CASE, VALID, a["observed_at"])
    assert incomplete == review(partial, VALID, a["observed_at"])
    assert incomplete["observations"] == [a] and incomplete["reason"] == "INCOMPLETE_EVIDENCE"
    assert incomplete["state"] == "HOLD" and incomplete["seats"] is None
    assert review(CASE, VALID, "2027-04-01T00:00:00Z")["prior"] is None
    assert review(CASE, VALID, b["observed_at"])["observations"] == [a, b]
    late = review(CASE, VALID, LATE)
    assert late["state"] == "REVIEW" and late["seats"] == 21 and late["selected_id"] == "line-72"
    assert late["observations"] == [a, b] and late["decision"] == decision
    assert late["prior"]["value"] == 16 and late["correction"]["supersedes"] == prior["id"]
    assert late["correction"]["observed_at"] == LATE and late["correction"]["id"] == decision["id"]
    _, resolved = corrected_source(source, decision)
    ref = late["correction"]["evidence_ref"]
    assert ref == dict(cut_id=decision["id"], record=2, sha256=digest(resolved["records"][1]))
    assert review(CASE, a["valid_from"], LATE)["seats"] == 21
    for at in (prior["valid_from"], a["valid_to"]):
        outside = review(CASE, at, LATE)
        assert outside["reason"] == "OUTSIDE_DISPUTE" and outside["correction"] is None
    assert CASE == original

    other = deepcopy(CASE)
    other["decision"].update(links={"line-72": "kite-hill", "row-98": "kite-pier"},
                             reason="An amended schedule places row-98 at Pier.")
    assert review(other, VALID, EARLY) == early
    assert review(other, VALID, LATE)["seats"] == 34
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "local.json"
        path.write_text(json.dumps(dict(CASE, decision=None)), encoding="utf-8")
        before = cli(path, EARLY, 3)
        assert json.loads(before) == early and json.loads(cli(path, LATE, 3))["state"] == "HOLD"
        path.write_text(json.dumps(CASE), encoding="utf-8")
        assert cli(path, EARLY, 3) == before
        assert json.loads(cli(path, LATE, 0)) == late
        assert read_json(path) == CASE
        path.write_text('{"source": {}, "source": {}, "decision": null}', encoding="utf-8")
        assert json.loads(cli(path, LATE, 2)) == dict(state="INVALID", reason="duplicate_json_key",
                                                    authority="none", external_actions=0)


def check_invalid():
    changes = [
        ("decision", dict(reviewer="")), ("decision", dict(reason=" ")),
        ("decision", dict(observed_at="2027-04-04T12:00:00Z")),
        ("decision", dict(links={"line-72": "kite-pier"})),
        ("decision", dict(links={"line-72": "kite-pier", "row-98": "kite-pier"})),
        ("decision", dict(links={"line-72": "kite-pier", "row-98": "third"})),
        ("decision", dict(id="row-98")), ("decision", dict(grant=True)),
        ("decision", dict(id="order-book")), ("decision", dict(id="amendment-log")),
        (0, dict(value=17)), (1, dict(value=True)), (2, dict(value=35)),
        (1, dict(candidates=["kite-pier", "kite-pier"])), (2, dict(id="line-72")),
        (1, dict(cut_id="provisioning-log")), (1, dict(valid_to="2027-04-02T00:00:00Z")),
        (2, dict(observed_at="2027-04-31T10:00:00Z")),
    ]
    for target, delta in changes:
        case = deepcopy(CASE)
        row = case["decision"] if target == "decision" else case["source"]["records"][target]
        row.update(delta)
        try:
            review(case, VALID, LATE)
        except Reject as exc:
            if delta in (dict(value=17), dict(value=35)):
                assert exc.code == "stale_decision"
            continue
        raise AssertionError(delta)


def check_graph(directory):
    sys.path.insert(0, str(directory.resolve(strict=True)))
    from motivegraph.temporal import query

    _, source = corrected_source(CASE["source"], CASE["decision"])
    packet = emit(source)
    prefix = emit(dict(source, records=source["records"][:1]))
    prior, corrected = packet["revisions"]
    baseline = dict(valid_at=VALID, known_at=EARLY, facts_sha256=digest(dict(seats=prior)))
    edge = {"from": "seats", "relation": "supports", "status": "asserted"}
    book = dict(schema="context-register/1", scope=packet["scope"], entity=packet["entity"],
                complete=True, baseline=baseline, approvals=[dict(id="capacity", edges=[edge])])
    early = query(packet, book, "as-of", VALID, EARLY)
    assert early == query(prefix, book, "as-of", VALID, EARLY)
    assert early["after"]["facts"]["seats"] == prior and not early["after"]["corrections"]
    after = query(packet, book, "as-of", VALID, LATE)["after"]
    assert after["facts"]["seats"] == corrected == review(CASE, VALID, LATE)["correction"]
    assert after["corrections"][0]["prior"] == prior["id"]
    assert query(packet, book, "as-of", corrected["valid_to"], LATE)["after"]["facts"]["seats"] == prior
    print("Passed Approval Graph as-of replay, correction pointer and interval end.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--graph-dir", type=Path, help="trusted local Approval Graph source directory")
    args = parser.parse_args()
    check_replay()
    check_invalid()
    print("Passed disputed links, correction, byte-identical earlier replay and invalid inputs.")
    if args.graph_dir:
        check_graph(args.graph_dir)
