"""Reproduce one decision, an unsafe input and its repair with local fictional data."""
import json
from pathlib import Path
from shutil import copytree
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent


def need(ok, message):
    if not ok:
        raise ValueError(message)


def call(entry, *args, code=0):
    cmd = [sys.executable, "-I", "-B", "-S"]
    if entry.endswith(".py"):
        cmd.append(entry)
    else:
        cmd.extend(["-c", "import runpy,sys;sys.path.insert(0,'.');"
                    "runpy.run_module(sys.argv.pop(1),run_name='__main__',alter_sys=True)", entry])
    step = subprocess.run([*cmd, *map(str, args)], cwd=ROOT, stdin=subprocess.DEVNULL,
                          capture_output=True, timeout=45)
    need(step.returncode == code, f"Check the {entry} example. Expected exit {code}, got {step.returncode}.")
    result = json.loads(step.stdout)
    for row in result if isinstance(result, list) else [result]:
        need(row.get("external_actions", 0) == 0 and row.get("authority", "none") == "none", "Unexpected scope")
    return result


def output(facts, *lines):
    facts["effectCount"] = 0
    print(json.dumps(facts, sort_keys=True) if "--json" in sys.argv else "\n".join(lines))


# The allocation example and the imported book have separate IDs, controls and amounts.
exposure = call("crm_reconcile.exposure")
west, = (r for r in exposure["owners"] if r["owner"] == "West")
need(exposure["equal_totals"] and west["original"] == 1200000 and west["imported"] == 3000000
     and west["held"] == 1800000 and west["matched"] == 1200000, "Owner bridge")
deal, = exposure["changes"]
need(deal["deal"] == "D7" and deal["check"] == "BRANCH_MISMATCH", "Wrong-site diagnostic")
review = call("examples/run_review.py", "--json")
first, = review["original"]["items"]
need(first["exposure_minor"] == 4650001 and review["retry"]["changes"] == 0
     and review["reopened"]["due"] == first["due"] and review["revoked_export"] == "DENIED", "Reversal")

with TemporaryDirectory() as work:
    tmp = Path(work)
    folder = copytree(ROOT / "examples/import", tmp / "input")
    args = ("--exports", folder / "exports", "--map", folder / "map.json",
            "--roster", folder / "steward/roster.json", "--out")
    manifest = folder / "exports/staged/manifest.json"
    original = manifest.read_bytes()
    broken = json.loads(original)
    broken["pages"].update(received=0, complete=False)
    manifest.write_text(json.dumps(broken), "utf8")
    stopped = call("crm_reconcile.prepare", *args, tmp / "blocked", code=4)
    need(stopped["state"] == "UNVERIFIED" and stopped["issues"][0]["code"] == "incomplete_pages"
         and not (tmp / "blocked").exists(), "Missing page")
    manifest.write_bytes(original)
    fixed = call("crm_reconcile.prepare", *args, tmp / "complete", code=3)
    need(fixed["state"] == "HOLD" and fixed["totals_cents"]["USD"]["held"] == 4650001
         and fixed["totals_cents"]["EUR"]["held"] == 0, "Separate currencies")

output({"unit":"USD cents", "owners":exposure["owners"], "issue":deal["check"],
        "secondBook":first["exposure_minor"], "missingPage":stopped["state"],
        "complete":fixed["state"], "retry":review["retry"]["changes"],
        "revoked":review["revoked_export"]},
       "Both totals are $30,000. West shows $18,000 on the wrong site and $12,000 matched.",
       "Separate import · missing page blocked. Complete export · $46,500.01 held.",
       "Review the link, correct it once and retry. Zero extra changes.",
       "Undo restores the due date. Revocation prevents export. No CRM connection.")
