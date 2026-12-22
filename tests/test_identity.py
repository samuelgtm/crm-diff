import json
import unittest

from crm_reconcile.comparison import Case, compare, decide
from crm_reconcile.identity import Mapping, resolve
from crm_reconcile.inputs import Reject
from tests.support import StagedCase


class DecisionTable(StagedCase):
    def run_case(self):
        return compare(Case.load(self.root))

    def test_shared_domain_does_not_authorize_a_merge(self):
        report = self.run_case()
        self.assertTrue(report["blind_pass"])
        self.assertEqual(report["population_issues"], [])
        self.assertEqual([r["deal"] for r in report["review"]], ["D7"])
        self.assertEqual(report["review"][0]["reason"], "BRANCH_MISMATCH")
        self.assertEqual(report["review"][0]["suggestions"], ["DOMAIN_COLLISION"])
        self.assertEqual(report["links"][1]["state"], "ELIGIBLE")
        self.assertEqual(report["totals_cents"]["USD"], {
            "source": 3_000_000, "raw": 3_000_000, "eligible": 1_200_000,
            "held": 1_800_000, "unexplained_missing": 0,
            "naive_owners": {"West": 3_000_000}, "eligible_owners": {"West": 1_200_000},
            "residual": 0,
        })

    def test_missing_stale_and_many_to_one_do_not_promote(self):
        for operation, reason in [
            (lambda m: m.pop(0), "MAP_MISSING"),
            (lambda m: m[0].update(approved=False), "MAP_UNAPPROVED"),
            (lambda m: m[0].update(valid_until="2026-06-30T23:59:59Z"), "MAP_EXPIRED_OR_FUTURE"),
            (lambda m: m[0].update(valid_from="2026-07-01T00:00:00Z"), "MAP_EXPIRED_OR_FUTURE"),
            (lambda m: m.append(m[0].copy()), "MAP_AMBIGUOUS"),
            (lambda m: m[0].update(branch_id="W"), "MERGE_UNSUPPORTED"),
            (lambda m: m[0].update(branch_id="other"), "UNKNOWN_TARGET"),
        ]:
            with self.subTest(reason=reason):
                self.reset_case()
                self.edit_json("crosswalk.json", lambda v: operation(v["mappings"]))
                self.assertEqual(decide(Case.load(self.root))[0].reason, reason)

    def test_order_is_irrelevant_but_a_policy_change_is_not(self):
        before = Case.load(self.root)
        self.edit_json("crosswalk.json", lambda v: v["mappings"].reverse())
        self.assertEqual(before.signature, Case.load(self.root).signature)
        self.edit_json("crosswalk.json", lambda v: v["mappings"][1].update(approved=False))
        self.assertNotEqual(before.signature, Case.load(self.root).signature)

    def test_wrong_scope_and_revision_are_state_conflicts(self):
        for change in ({"workspace": "wrong"}, {"revision": 2}, {"source": "other"}, {"target": "other"}):
            self.reset_case()
            self.edit_json("crosswalk.json", lambda v: v.update(change))
            with self.assertRaises(Reject) as ctx:
                self.run_case()
            self.assertEqual(ctx.exception.status, 5)

    def test_known_owner_parent_and_primary_person_outweigh_suggestions(self):
        for file, old, new, reason in [
            ("accounts.csv", "E,ALDER,", "E,NEW,", "PARENT_CONFLICT"),
            ("accounts.csv", ",East,00104", ",West,00104", "OWNER_CONFLICT"),
            ("contacts.csv", "P1,E", "P1,W", "CONTACT_CONFLICT"),
            ("deals.csv", "P1,", "P2,", "CONTACT_CHANGED"),
            ("deals.csv", "18000.00", "17999.99", "DEAL_CHANGED"),
        ]:
            self.reset_case()
            self.replace(file, old, new)
            self.assertEqual(self.run_case()["review"][0]["reason"], reason)

    def test_missing_record_is_not_lost_and_new_record_is_not_evidence(self):
        self.replace("deals.csv", "D7,", "D9,")
        result = self.run_case()
        self.assertTrue(result["blind_pass"])
        self.assertEqual([r["reason"] for r in result["review"]], ["MISSING_STAGED", "MISSING_SOURCE"])
        self.assertEqual(result["totals_cents"]["USD"]["unexplained_missing"], 1_800_000)
        self.assertEqual(result["totals_cents"]["USD"]["held"], 1_800_000)

    def test_changed_unreferenced_person_still_requires_review(self):
        self.replace("deals.csv", "D7,W", "D7,E")
        self.replace("contacts.csv", "P5,Q", "P5,E")
        result = self.run_case()
        self.assertFalse(result["review"])
        self.assertEqual(result["status"], "REVIEW")
        self.assertEqual(result["population_issues"][0]["reason"], "CONTACT_CONFLICT")

    def test_no_source_fields_or_private_keys_in_report(self):
        for side in ("source", "staged"):
            self.replace("accounts.csv", "Alder Supply", "not-for-output@example.invalid", side)
            self.replace("deals.csv", "D7,", "sensitive-private-key,", side)
            self.replace("accounts.csv", ",East,00104", ",private-owner,00104", side)
        output = json.dumps(self.run_case())
        for secret in ("@example", "private-key", "alder.example", "private-owner", "00104", "P1"):
            self.assertNotIn(secret, output)

    def test_amounts_are_never_combined_across_currencies(self):
        for side in ("source", "staged"):
            self.replace("deals.csv", "12000.00,USD", "12000.00,EUR", side)
        totals = self.run_case()["totals_cents"]
        self.assertEqual(totals["USD"]["held"], 1_800_000)
        self.assertEqual(totals["EUR"]["eligible"], 1_200_000)
        self.assertEqual(totals["EUR"]["held"], 0)


class KeyBoundary(unittest.TestCase):
    def test_half_open_handoff_from_one_mapping_to_another(self):
        rows = (
            Mapping("X", "E", True, "2025", "2026"),
            Mapping("X", "W", True, "2026", "2027"),
        )
        self.assertEqual(resolve(rows, "2026")["X"].target, "W")
