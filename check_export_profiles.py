"""Check fictional export coverage, equivalence, evidence and fail-closed CLI responses."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import commercial
from export_profiles import PROFILES, Reject, digest, load, reconcile

EXAMPLE = ROOT / "examples/profiles"
POPULATION_PIN = "12d553b4d300bfc9dc13ca92a61269ec5072c65f48e6710470aa23980e1d7c22"
PIN = "0b4a8e60ce7e3b97c0803b45449110a8898779927f08e4c66a1aa6cb71ec3b4f"
CONTROL = load(EXAMPLE / "coverage.json")
DOCS = {name: load(EXAMPLE / (name + ".json")) for name in PROFILES}
CRM_PIN = "cad11160bdcf2166309e2c0e423e370a6973cac619dc829ae895bd8cb3d23174"
CRM_CONTROL = load(EXAMPLE / "coverage-three-crm.json")
CRM_DOCS = {name: load(EXAMPLE / (name + ".json")) for name in ("salesforce", "hubspot", "zoho")}


class Profiles(unittest.TestCase):
    def test_population(self):
        result = reconcile(CONTROL, DOCS, PIN)
        self.assertEqual(result["sha256"], "12b673e58aca1821903794bcecebeb7b7a0240a26bd7f34a895e3e5719c56b8f")
        self.assertEqual(result, reconcile(CONTROL, DOCS, PIN))
        self.assertEqual((result["state"], result["certified"], result["active"], result["deleted"]),
                         ("REVIEW", True, 2, 1))
        self.assertEqual((result["authority"], result["external_actions"]), ("none", 0))
        self.assertEqual(result.pop("sha256"), digest(result))
        population = result["population"]
        self.assertEqual(digest(population), result["population_sha256"])
        self.assertEqual(digest(population), POPULATION_PIN)
        active, _ = commercial.records((ROOT / "examples/commercial/current.csv").read_bytes(),
                                       result["scope"])
        self.assertEqual(active, {ref: {k: row[k] for k in ("deal_owner", "currency", "amount_minor")}
                                  for ref, row in population.items() if not row["deleted"]})
        eur = next(r for r in population.values() if r.get("currency") == "EUR")
        self.assertEqual((eur["effective_at"], eur["observed_at"]),
                         ("2026-11-01T05:30:00Z", "2026-11-01T06:30:00Z"))
        for name, doc in DOCS.items():
            proof = result["evidence"][name]
            self.assertEqual(proof["source_sha256"], digest(doc))
            self.assertEqual(proof["mapping_sha256"], digest(PROFILES[name]))
            self.assertEqual(proof["population_sha256"], digest(population))
            self.assertEqual(proof["page_sha256"], list(map(digest, doc["pages"])))
            self.assertEqual(proof["positions"].keys(), population.keys())
            for ref, pointer in proof["positions"].items():
                raw = doc["pages"][pointer["page"] - 1]["rows"][pointer["row"] - 1]
                self.assertEqual(pointer["sha256"], digest(raw))
                native = raw[PROFILES[name]["fields"]["deal"]]
                link = next(r for r in CONTROL["deals"] if r[name] == native)
                self.assertEqual(ref, "deal-" + digest([result["scope"], "deal", link["id"]])[:24])
        for key in ("SF-25", "W026", "demo-ledger", "page-2", "D27", "SF-B"):
            self.assertNotIn(key, json.dumps(result))

    def refused(self, reason, docs=DOCS, control=CONTROL, status=4, pin=None, mode="warehouse",
                expect_population=None):
        with self.assertRaises(Reject) as caught:
            reconcile(control, docs, pin or digest(control), mode=mode, expect_population=expect_population)
        self.assertEqual((caught.exception.code, caught.exception.status), (reason, status))

    def test_shared_cent_error(self):
        for mode, baseline, exports, pin in (("warehouse", CONTROL, DOCS, PIN),
                                             ("three-crm", CRM_CONTROL, CRM_DOCS, CRM_PIN)):
            with self.subTest(mode=mode):
                control, docs = deepcopy(baseline), deepcopy(exports)
                docs["salesforce"]["pages"][0]["rows"][0]["Amount"] = "12500.01"
                docs["hubspot"]["pages"][0]["rows"][1]["amount"] = "12500.01"
                if mode == "warehouse":
                    docs["warehouse"]["pages"][0]["rows"][2]["amount_minor"] = 1250001
                else:
                    docs["zoho"]["pages"][0]["rows"][0]["Amount"] = "12500.01"
                self.refused("page_changed", docs, control, mode=mode, expect_population=POPULATION_PIN)
                for name, doc in docs.items():
                    control["sources"][name]["page_sha256"] = list(map(digest, doc["pages"]))
                self.refused("control_changed", docs, control, pin=pin, mode=mode,
                             expect_population=POPULATION_PIN)
                result = reconcile(control, docs, digest(control), mode=mode)
                self.assertEqual(result["state"], "REVIEW")
                self.assertNotEqual(result["population_sha256"], POPULATION_PIN)
                self.refused("population_changed", docs, control, mode=mode,
                             expect_population=POPULATION_PIN)

    def test_three_crm(self):
        result = reconcile(CRM_CONTROL, CRM_DOCS, CRM_PIN, mode="three-crm")
        self.assertEqual(result["sha256"], "5a54f252f36da71d0110873b07214a566bba2747fe0c0998e6abf17577160eac")
        self.assertEqual(result["schema"], "deal-reconciliation/2")
        self.assertEqual((result["state"], result["certified"], result["active"], result["deleted"]),
                         ("REVIEW", True, 2, 1))
        self.assertEqual((result["authority"], result["external_actions"]), ("none", 0))
        self.assertEqual(result["population"], reconcile(CONTROL, DOCS, PIN)["population"])
        self.assertEqual(result["evidence"].keys(), CRM_DOCS.keys())
        proof = result["evidence"]["zoho"]
        self.assertEqual(proof["profile"], "zoho-deal/1")
        self.assertEqual(proof["source_sha256"], digest(CRM_DOCS["zoho"]))
        self.assertEqual(proof["population_sha256"], digest(result["population"]))
        deleted = next(ref for ref, row in result["population"].items() if row["deleted"])
        self.assertEqual(proof["positions"][deleted], dict(
            page=1, row=3, sha256=digest(CRM_DOCS["zoho"]["pages"][0]["rows"][2])))
        self.assertEqual(result.pop("sha256"), digest(result))

    def test_modes_are_distinct(self):
        self.refused("control_version", CRM_DOCS, CRM_CONTROL, status=2)
        self.refused("control_version", status=2, mode="three-crm")
        self.refused("incomplete_sources", DOCS, CRM_CONTROL, mode="three-crm")
        self.refused("incomplete_sources", CRM_DOCS)
        self.refused("profile", dict(CRM_DOCS, zoho=DOCS["warehouse"]), CRM_CONTROL,
                     status=2, mode="three-crm")

    def test_three_crm_drift_and_coverage(self):
        control = deepcopy(CRM_CONTROL)
        control["sources"]["zoho"]["mapping_sha256"] = "0" * 64
        self.refused("control_changed", CRM_DOCS, control, pin=CRM_PIN, mode="three-crm")
        self.refused("mapping_changed", CRM_DOCS, control, mode="three-crm")
        docs = deepcopy(CRM_DOCS)
        page = docs["zoho"]["pages"][0]
        page["rows"][0]["Amount"] = "12500.01"
        self.refused("page_changed", docs, CRM_CONTROL, mode="three-crm")
        control = deepcopy(CRM_CONTROL)
        control["sources"]["zoho"]["page_sha256"] = [digest(page)]
        self.refused("population_mismatch", docs, control, mode="three-crm")
        docs = deepcopy(CRM_DOCS)
        page = docs["zoho"]["pages"][0]
        page["rows"].pop()  # Both active deals still match.
        control["sources"]["zoho"]["page_sha256"] = [digest(page)]
        self.refused("incomplete_roster", docs, control, mode="three-crm")
        docs["zoho"]["pages"].clear()
        self.refused("incomplete_pages", docs, CRM_CONTROL, mode="three-crm")

    def test_three_crm_rows_and_links(self):
        for kind in ("deals", "sellers"):
            control = deepcopy(CRM_CONTROL)
            control[kind][1]["zoho"] = control[kind][0]["zoho"]
            self.refused("ambiguous_link", CRM_DOCS, control, mode="three-crm")
        for index, delta, reason, status in (
                (0, dict(id="25"), "unknown_deal", 4),
                (0, dict(Owner_Id="2"), "unknown_seller", 4),
                (1, dict(id="0025"), "duplicate_deal", 4),
                (0, dict(Owner={"id": "002"}), "invalid_shape", 2),
                (0, dict(Amount=12500), "invalid_amount", 2),
                (2, dict(Deleted="true"), "invalid_deletion", 2),
                (2, dict(Amount="0"), "tombstone_payload", 4),
                (0, dict(Deleted=True, Amount=None, Currency=None, Owner_Id=None),
                 "deletion_mismatch", 4)):
            with self.subTest(delta=delta):
                docs = deepcopy(CRM_DOCS)
                docs["zoho"]["pages"][0]["rows"][index].update(delta)
                self.refused(reason, docs, CRM_CONTROL, status, mode="three-crm")

    def test_control(self):
        changed = deepcopy(CONTROL)
        changed["sources"]["salesforce"]["page_sha256"].pop()
        self.refused("control_changed", control=changed, pin=PIN)
        self.refused("incomplete_pages", control=changed)
        changed = deepcopy(CONTROL)
        changed["sources"]["warehouse"]["mapping_sha256"] = "0" * 64
        self.refused("mapping_changed", control=changed)
        self.refused("partial_population", control=dict(CONTROL, population="delta"))
        self.refused("invalid_cut", control=dict(CONTROL, known_at="2026-11-02T12:00:00Z"), status=2)
        for kind in ("deals", "sellers"):
            for field in ("id", *PROFILES):
                changed = deepcopy(CONTROL)
                changed[kind][1][field] = changed[kind][0][field]
                self.refused("duplicate_canonical_id" if field == "id" else "ambiguous_link",
                             control=changed)
        for field in ("cut_id", "scope", "as_of", "known_at", "population", "batch"):
            docs = deepcopy(DOCS)
            docs["hubspot"][field] = "other"
            self.refused("cut_mismatch", docs)

    def test_pages(self):
        for name in PROFILES:
            for index in range(len(DOCS[name]["pages"])):
                docs = deepcopy(DOCS)
                docs[name]["pages"].pop(index)
                self.refused("incomplete_pages", docs)
        for i, delta, reason in (
                (0, dict(cursor="start"), "page_sequence"), (1, dict(number=1), "page_sequence"),
                (1, dict(cursor="gap"), "page_sequence"), (1, dict(next=None), "cursor_boundary"),
                (1, dict(next="page-2"), "cursor_cycle"), (2, dict(next="more"), "cursor_boundary"),
                (0, dict(rows=[]), "page_size")):
            docs = deepcopy(DOCS)
            docs["salesforce"]["pages"][i].update(delta)
            self.refused(reason, docs)
        docs = deepcopy(DOCS)
        docs["salesforce"]["pages"][2]["rows"] = docs["salesforce"]["pages"][0]["rows"]
        self.refused("duplicate_deal", docs)
        docs = deepcopy(DOCS)
        docs["warehouse"]["pages"][0]["rows"].reverse()
        self.refused("page_changed", docs)

    def test_independently_pinned_disagreements(self):
        # Simulate new, intact extracts. Page integrity alone must never imply agreement.
        for delta in (dict(seller_key="WB"), dict(amount_minor=800001), dict(currency="USD"),
                      dict(effective_at="2026-11-01T05:30:01Z"),
                      dict(observed_at="2026-11-01T06:30:01Z"), None):
            control, docs = deepcopy(CONTROL), deepcopy(DOCS)
            page = docs["warehouse"]["pages"][0]
            if delta is None:
                page["rows"].pop(0)
            else:
                page["rows"][1].update(delta)
            control["sources"]["warehouse"]["page_sha256"] = [digest(page)]
            self.refused("incomplete_roster" if delta is None else "population_mismatch", docs, control)

    def test_rows(self):
        for delta, reason, status in (
                (dict(deal_key="other"), "unknown_deal", 4),
                (dict(seller_key="other"), "unknown_seller", 4),
                (dict(is_deleted=True), "tombstone_payload", 4),
                (dict(is_deleted=True, amount_minor=None, seller_key=None, currency=None),
                 "deletion_mismatch", 4),
                (dict(is_deleted=0), "invalid_deletion", 2),
                (dict(amount_minor=True), "invalid_integer", 2),
                (dict(amount_minor=10**14), "invalid_amount", 2),
                (dict(currency="JPY"), "unsupported_currency", 2),
                (dict(authority="approve"), "invalid_shape", 2),
                (dict(effective_at="2026-11-03T12:00:01Z"), "outside_cut", 4),
                (dict(observed_at="2026-11-04T12:00:01Z"), "outside_cut", 4),
                (dict(observed_at="2026-11-03T11:59:59Z"), "outside_cut", 4)):
            docs = deepcopy(DOCS)
            docs["warehouse"]["pages"][0]["rows"][2].update(delta)
            self.refused(reason, docs, status=status)
        for amount in (8000, "8,000", "8000.001", "-8000", "8e3", True):
            docs = deepcopy(DOCS)
            docs["hubspot"]["pages"][0]["rows"][0]["amount"] = amount
            self.refused("invalid_amount", docs, status=2)
        for stamp in ("2026-02-29T12:00:00Z", "2026-11-03T12:00:00", "2026-11-03T12:00:00-00:00",
                      "2026-11-03T12:00:00+14:01", "2026-11-03T12:00:00+05:60"):
            docs = deepcopy(DOCS)
            docs["salesforce"]["pages"][0]["rows"][0]["EffectiveAt__c"] = stamp
            self.refused("invalid_clock", docs, status=2)

    def test_cli(self):
        def run(folder, status, reason=None, *, three_crm=False, population=None):
            flags = ["--mode", "three-crm"] if three_crm else []
            if population is not None:
                flags.extend(["--expect-population", population])
            control = "coverage-three-crm.json" if three_crm else "coverage.json"
            pin = CRM_PIN if three_crm else PIN
            proc = subprocess.run([sys.executable, "-I", "-B", "-S", ROOT / "export_profiles.py",
                                   folder, *flags, "--control", EXAMPLE / control, "--expect", pin],
                                  capture_output=True, timeout=20)
            self.assertEqual(proc.returncode, status, proc.stderr)
            self.assertFalse(proc.stderr)
            response = json.loads(proc.stdout)
            if status:
                schema = "deal-reconciliation/2" if three_crm else "deal-reconciliation/1"
                self.assertEqual(response, dict(schema=schema, certified=False,
                                                state="UNVERIFIED" if status == 4 else "INVALID",
                                                reason=reason, authority="none", external_actions=0))
            elif three_crm:
                self.assertEqual(response, reconcile(CRM_CONTROL, CRM_DOCS, CRM_PIN, mode="three-crm"))
            else:
                self.assertEqual(response, reconcile(CONTROL, DOCS, PIN))

        for three_crm in (False, True):
            with self.subTest(three_crm=three_crm):
                run(EXAMPLE, 0, three_crm=three_crm)
                run(EXAMPLE, 0, three_crm=three_crm, population=POPULATION_PIN)
                run(EXAMPLE, 4, "population_changed", three_crm=three_crm, population="0" * 64)
                run(EXAMPLE, 2, "invalid_sha256", three_crm=three_crm, population="g" * 64)
                run(EXAMPLE, 2, "invalid_sha256", three_crm=three_crm, population="")
        with TemporaryDirectory() as tmp:
            folder = Path(tmp).resolve()
            run(folder, 4, "missing_input")
            docs = deepcopy(DOCS)
            for name, doc in docs.items():
                (folder / (name + ".json")).write_text(json.dumps(doc), encoding="utf-8")
            run(folder, 4, "missing_input", three_crm=True)
            docs["salesforce"]["pages"].pop(1)
            (folder / "salesforce.json").write_text(json.dumps(docs["salesforce"]), encoding="utf-8")
            run(folder, 4, "incomplete_pages")
            (folder / "salesforce.json").write_text('{"demo":1,"demo":2}', encoding="utf-8")
            run(folder, 2, "duplicate_json_key")


if __name__ == "__main__":
    unittest.main()
