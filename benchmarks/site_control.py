"""Compare a copied mapping with a separate fictional steward record."""
from dataclasses import replace
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))


def run() -> dict:
    from crm_reconcile.comparison import Case, compare
    from crm_reconcile.inputs import read_json
    from crm_reconcile.journal import State
    from crm_reconcile.review import Access, SiteControl, admit_register, audit_register, queue

    folder = ROOT / "examples/site-swap"
    case = Case.load(folder)
    supplied = read_json(folder / "registry.json")
    # Only this fictional host, outside the import, supplies these expectations.
    separate = SiteControl(read_json(ROOT / "examples/controls/site-swap.json"), "sites-2",
                           "3541c510381ba957fbc9aedbb2645b84fdabb136c71a670c7f8385f2a4c23ad2",
                           frozenset({"import"}), frozenset({"territory-book"}))
    access = Access(frozenset(case.source.deals), 1, "territory")
    empty = State(0, {}, {})
    old = audit_register(case, supplied, access)
    result = {"schema": "site-admission/1", "synthetic": True, "authority": "none",
              "comparison": compare(case)["status"], "copied_register_holds": len(old.quarantined)}
    for name, control in (("unavailable", None),
                          ("shared_origin", replace(separate, reference_origins=separate.export_origins)),
                          ("separate", separate)):
        checked = admit_register(case, supplied, access, control, now="2026-07-01T10:00:00Z")
        units = queue(case, empty, checked, include_matches=True)
        held = [u for u in units if u.members[0].reason != "MATCH"]
        result[name] = dict(admission=checked.admission, deals=sum(len(u.members) for u in held),
                            held_usd_minor=sum(u.cents for u in held),
                            unaffected=sum(len(u.members) for u in units if u.members[0].reason == "MATCH"))
    return result


if __name__ == "__main__":
    print(json.dumps(run(), sort_keys=True, indent=2))
