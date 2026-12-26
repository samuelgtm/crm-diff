"""Check the fictional revision stream and its local record pointers."""
from copy import deepcopy
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from revisions import Reject, digest, emit, read_json

ROOT = Path(__file__).resolve().parent
source = read_json(ROOT / "examples/context/source.json")
packet = emit(source)
assert packet["state"] == "REVIEW" and not packet["quarantine"]
assert packet["authority"] == "none" and packet["external_actions"] == 0
assert packet["entity"] == "deal-e2841bbeb3d7d325c8097136"
assert len(packet["revisions"]) == len(source["records"]) == 17
assert emit(source) == packet
for revision in packet["revisions"]:
    ref = revision["evidence_ref"]
    record = source["records"][ref["record"] - 1]
    assert ref["sha256"] == digest(record) and ref["cut_id"] == record["cut_id"]
    assert revision["id"] == record["id"] and revision["entity"] == packet["entity"]
    assert revision["scope"] == packet["scope"]
    if revision["predicate"] == "owner":
        assert revision["value"] != record["value"] and revision["value"].startswith("seller-")

seats = [r for r in packet["revisions"] if r["predicate"] == "seats"]
assert [r["value"] for r in seats] == [12, 9] and seats[1]["supersedes"] == seats[0]["id"]
assert seats[1]["valid_from"] < seats[1]["observed_at"]
earlier = emit(dict(source, records=source["records"][:12]))
assert earlier["revisions"] == packet["revisions"][:12]

for links in ([], ["other"], ["sample-17", "other"], ["sample-17", "sample-17"]):
    changed = deepcopy(source)
    changed["records"][-1]["candidates"] = links
    held = emit(changed)
    assert held["state"] == "HOLD" and not held["revisions"]
    assert held["quarantine"] == [{"record": 17, "reason": "UNRESOLVED_LINK"}]
duplicate = emit(dict(source, records=source["records"] + [source["records"][0]]))
assert [q["record"] for q in duplicate["quarantine"]] == [1, 18] and not duplicate["revisions"]

for position, delta in ((0, dict(valid_to="2027-01-01T00:00:00Z")), (2, dict(value=True)),
                        (3, dict(value=0)), (6, dict(value="USD")), (7, dict(value={})),
                        (8, dict(value={"slot": {"start": "bad", "end": "bad"}})),
                        (9, dict(value="2027-02-29T00:00:00Z")), (10, dict(value=1)),
                        (12, dict(supersedes="owner-1")), (14, dict(supersedes=None)),
                        (15, dict(observed_at="2027-01-02T00:00:00Z")), (16, dict(authority="grant"))):
    changed = deepcopy(source)
    changed["records"][position].update(delta)
    try:
        emit(changed)
    except Reject:
        continue
    raise AssertionError(position)
print("Passed canonical revisions, local pointers, late correction, ambiguous links, duplicate IDs and strict types.")
