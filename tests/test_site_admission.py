"""Truth labels are for assertions only. Never use the staged map to build a steward record."""
from dataclasses import replace
from pathlib import Path
import unittest

from crm_reconcile.comparison import Case, compare
from crm_reconcile.inputs import Reject, digest, read_json
from crm_reconcile.journal import State
from crm_reconcile.review import Access, audit_register, preview, queue

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
NOW = "2026-07-01T10:00:00Z"
END = "2026-07-01T10:10:00Z"
EMPTY = State(0, {}, {})
WRONG = {"T1", "T2", "T3"}


class IndependentRegister(unittest.TestCase):
    def setUp(self):
        self.case = Case.load(EXAMPLES / "site-swap")
        self.access = Access(frozenset(self.case.source.deals), 1, "reading-1")
        self.copy = read_json(EXAMPLES / "site-swap/registry.json")
        self.record = read_json(EXAMPLES / "controls/site-swap.json")

    def control(self):
        from crm_reconcile.review import SiteControl
        return SiteControl(self.record, "sites-2",
                           "3541c510381ba957fbc9aedbb2645b84fdabb136c71a670c7f8385f2a4c23ad2",
                           frozenset({"import"}), frozenset({"territory-book"}))

    def check(self, control, now=NOW, **kw):
        from crm_reconcile.review import admit_register
        return admit_register(kw.get("case", self.case), kw.get("raw", self.copy),
                              kw.get("access", self.access), control, now=now)

    def test_demo_keeps_the_labels_outside_the_reader(self):
        from benchmarks.site_control import run
        result = run()
        self.assertEqual((result["comparison"], result["copied_register_holds"]), ("CLEAN", 0))
        for key in ("unavailable", "shared_origin"):
            self.assertEqual(result[key], dict(admission="HOLD", deals=10, held_usd_minor=5500, unaffected=0))
        self.assertEqual(result["separate"], dict(admission="SITE_DISPUTE", deals=3, held_usd_minor=600, unaffected=7))

    def test_false_match_and_precise_quarantine(self):
        self.assertEqual(compare(self.case)["status"], "CLEAN")
        self.assertEqual(audit_register(self.case, self.copy, self.access).quarantined, set())
        checked = self.check(self.control())
        self.assertEqual(checked.quarantined, WRONG)
        units = queue(self.case, EMPTY, checked, include_matches=True)
        self.assertEqual({d.deal_id for u in units for d in u.members if d.reason == "MATCH"},
                         set(self.access.visible) - WRONG)
        held = [u for u in units if u.members[0].reason == "AUTHORITY_CONFLICT"]
        self.assertEqual(sum(u.cents for u in held), 600)
        for unit in held:
            with self.assertRaises(Reject):
                preview(self.case, EMPTY, unit, checked, reviewer="one", at=NOW, expires=END)

    def test_no_proof_or_shared_lineage_holds_population(self):
        c = self.control()
        for authority in (None, replace(c, expected_revision="newer"), replace(c, expected_digest="0"*64),
                          replace(c, export_origins=frozenset()), replace(c, reference_origins=frozenset()),
                          replace(c, reference_origins=frozenset({"import", "relabelled"}))):
            self.assertEqual(self.check(authority).quarantined, self.access.visible)
        for raw in (None, {}, {**self.copy, "revision": "older"}):
            self.assertEqual(self.check(c, raw=raw).quarantined, self.access.visible)
        for now in ("2026-06-30T12:00:00Z", "2026-07-02T00:00:00Z"):
            self.assertEqual(self.check(c, now).quarantined, self.access.visible)
        self.assertEqual(self.check(c, "2026-07-01T23:59:59Z").quarantined, WRONG)

    def test_preserve_prior_holds_and_hold_both_sides_of_alias(self):
        existing = replace(self.access, quarantined=frozenset({"T10"}))
        self.assertEqual(self.check(self.control(), access=existing).quarantined, WRONG | {"T10"})
        record = self.record
        record["bindings"]["cedar"] = "dune"
        control = replace(self.control(), expected_digest=digest(record))
        self.assertEqual(self.check(control).quarantined, self.access.visible)

    def test_partial_proof_is_local_only_if_population_is_known(self):
        self.record["bindings"].pop("dune")
        control = replace(self.control(), expected_digest=digest(self.record))
        self.assertEqual(self.check(control).quarantined, WRONG | {"T7", "T8", "T9", "T10"})
        self.record["population"].pop("T5")
        self.assertEqual(self.check(replace(control, expected_digest=digest(self.record))).quarantined,
                         self.access.visible)

    def test_scope_and_currency_match_before_partitioning(self):
        for key, other in (("purpose", "contact"), ("workspace", "elsewhere"), ("mapping_revision", True),
                           ("source_batch", "older"), ("scope", "quarter"), ("target_batch", "other"),
                           ("cutoff", "2026-06-30T23:59:58Z")):
            record = {**self.record, key: other}
            control = replace(self.control(), record=record, expected_digest=digest(record))
            self.assertEqual(self.check(control).quarantined, self.access.visible)
        for row in (["cedar", "EUR", 400], ["cedar", "USD", 401], ["cedar", "USD", True]):
            self.record["population"]["T4"] = row
            control = replace(self.control(), expected_digest=digest(self.record))
            self.assertEqual(self.check(control).quarantined, self.access.visible)

    def test_omitting_the_same_deal_from_both_cuts_stops_review(self):
        def drop(snapshot):
            counts = dict(snapshot.manifest.counts, deals=9)
            return replace(snapshot, manifest=replace(snapshot.manifest, counts=counts),
                           deals={k: v for k, v in snapshot.deals.items() if k != "T10"})

        smaller = replace(self.case, source=drop(self.case.source), staged=drop(self.case.staged))
        self.assertEqual(compare(smaller)["status"], "CLEAN")
        result = self.check(self.control(), case=smaller)
        self.assertEqual(result.admission, "HOLD")
        self.assertEqual(result.quarantined, set(smaller.source.deals))

    def test_repair_rechecks_every_assignment_and_keeps_the_first_hold(self):
        from crm_reconcile.identity import Crosswalk, Resolution
        from crm_reconcile.comparison import POLICY
        original = self.check(self.control())
        sites = self.record["bindings"]
        repaired = replace(self.case.staged, accounts=self.case.source.accounts,
                           contacts=self.case.source.contacts, deals=self.case.source.deals)
        walk = Crosswalk(3, digest(sites), {k: Resolution(v, "APPROVED") for k, v in sites.items()})
        case = replace(self.case, staged=repaired, walk=walk,
                       signature=digest([self.case.source.fingerprint(), repaired.fingerprint(),
                                         walk.signature, POLICY]))
        self.assertEqual(self.check(self.control(), case=case).quarantined, WRONG)
        result = self.check(self.control(), case=case, raw={**self.copy, "bindings": sites})
        self.assertEqual(result.quarantined, set())
        self.assertEqual(result.admission, "READY_FOR_REVIEW")
        self.assertEqual(queue(case, EMPTY, result), [])
        self.assertEqual(original.quarantined, WRONG)

    def test_copying_the_map_and_renaming_the_register_is_not_independence(self):
        copied = {**self.record, "bindings": self.copy["bindings"], "revision": "relabelled"}
        control = replace(self.control(), record=copied, expected_revision="relabelled",
                          expected_digest=digest(copied), reference_origins=frozenset({"other", "import"}))
        self.assertEqual(self.check(control, raw={**self.copy, "revision": "relabelled"}).quarantined,
                         self.access.visible)
