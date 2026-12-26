"""No original keys leave the diff. A stale approval cannot confirm a changed cut."""
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from commercial import Reject, confirm, reconcile


def reject(fn, *args):
    try:
        fn(*args)
    except Reject:
        return
    raise AssertionError("change was not held")


with TemporaryDirectory() as tmp:
    folder = Path(tmp) / "cuts"
    shutil.copytree(ROOT / "examples/commercial", folder)
    decision = json.loads((ROOT / "examples/commercial-review.json").read_bytes())
    diff = reconcile(folder)
    assert diff["unchanged"] == 1 and len(diff["events"]) == 1
    assert confirm(diff, decision)["change"]["event"] == decision["event"]
    assert '"D25"' not in json.dumps(diff)
    path = folder / "current.csv"
    original = path.read_bytes()
    for a, b in ((b"D26", b"D25"), (b"D26", b"D27"), (b"OwnerId", b"Owner")):
        path.write_bytes(original.replace(a, b))
        reject(reconcile, folder)
    for a, b in ((b"R2", b"R3"), (b"USD", b"EUR"), (b"12500", b"12501")):
        path.write_bytes(original.replace(a, b))
        reject(confirm, reconcile(folder), decision)
print("Passed CRM cut controls, stale evidence and owner identity checks.")
