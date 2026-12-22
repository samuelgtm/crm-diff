from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
import sqlite3
import threading

from crm_reconcile.comparison import Case
from crm_reconcile.inputs import Reject
from crm_reconcile.journal import State, read_state
from crm_reconcile.review import Access, Fault, audit_register, commit, preview, queue, start
from tests.support import StagedCase

AT = "2026-07-01T10:00:00Z"
END = "2026-07-01T10:10:00Z"


class Review(StagedCase):
    def setUp(self):
        super().setUp()
        self.db = self.root / "work.sqlite"
        base = Case.load(self.root)
        a, b = base.source, base.staged
        # Two independently supported links. D10 has a changed contact and must dissent.
        a = replace(a, deals={**a.deals, **{n: replace(a.deals["D7"], deal_id=n) for n in ("D9", "D10")}})
        b = replace(b, deals={**b.deals, **{n: replace(b.deals["D7"], deal_id=n, contact_id=contact)
                                             for n, contact in (("D9", "P1"), ("D10", "P3"))}})
        self.case = replace(base, source=a, staged=b, signature="fixture-2")
        self.start = State(0, {}, {})
        self.access = Access(frozenset(b.deals), 1, "claim-1")
        self.log = Fault("job-7", self.case.signature, "E", "W", "E", frozenset(b.deals))
        self.units = queue(self.case, self.start, self.access, [self.log])
        self.request = preview(self.case, self.start, self.units[0], self.access, reviewer="one", at=AT, expires=END)

    def apply(self, request, **kw):
        with closing(sqlite3.connect(self.db, isolation_level=None)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            start(db)
            args = dict(approved=True, reviewer="one", now=AT, current_access=lambda: self.access, faults=[self.log])
            return commit(db, self.case, request, **{**args, **kw})

    def test_dissent_and_stale_proof(self):
        self.assertEqual([[d.deal_id for d in u.members] for u in self.units], [["D7", "D9"], ["D10"]])
        with self.assertRaisesRegex(Reject, "requires_source_review"):
            preview(self.case, self.start, self.units[1], self.access, reviewer="one", at=AT, expires=END)
        for faults in ([], [replace(self.log, snapshot="earlier")], [self.log]*2):
            self.assertEqual(len(queue(self.case, self.start, self.access, faults)), 3)
            with self.assertRaisesRegex(Reject, "stale_membership"):
                self.apply(self.request, faults=faults)
        for new in (replace(self.access, revision=2), replace(self.access, evidence_revision="claim-2"),
                    replace(self.access, visible=frozenset({"D7"})), replace(self.access, policy="other")):
            with self.assertRaises(Reject):
                self.apply(self.request, current_access=lambda: new)
        with self.assertRaisesRegex(Reject, "changed_proposal"):
            self.apply({**self.request, "proposals": self.request["proposals"][:1]})
        with self.assertRaises(Reject):
            self.apply(self.request, now=END)

    def test_independent_register_never_grants_authority(self):
        reg = dict(schema="site-register/1", owner="territory-control", workspace="north-demo",
                   source="legacy", target="cutover", cutoff=self.case.source.manifest.cutoff,
                   revision="site-1", bindings={"W": "W"})
        denied = audit_register(self.case, reg, self.access)
        self.assertEqual(denied.quarantined, {"D7", "D9", "D10"})
        self.assertEqual({d.reason for u in queue(self.case, self.start, denied, [self.log])
                          for d in u.members}, {"AUTHORITY_CONFLICT"})
        with self.assertRaises(Reject):
            self.apply(self.request, current_access=lambda: denied)
        with self.assertRaises(Reject):
            audit_register(self.case, {**reg, "bindings": {"E": "W", "W": "W"}}, self.access)
        new = audit_register(self.case, {**reg, "bindings": {"E": "E", "W": "W"}}, denied)
        self.assertEqual(new.quarantined, denied.quarantined)

    def test_atomic_and_replay(self):
        def stop_after_first(_):
            raise OSError("simulated interruption")
        with self.assertRaises(OSError):
            self.apply(self.request, checkpoint=stop_after_first)
        self.assertEqual(read_state(self.db, self.case), self.start)
        first = self.apply(self.request)
        second = self.apply(self.request, now=END)
        self.assertEqual((first["changes"], second["changes"]), (2, 0))
        self.assertEqual(first["receipt"], second["receipt"])
        self.assertEqual(read_state(self.db, self.case).changes, {"D7": "E", "D9": "E"})
        with self.assertRaises(Reject):
            self.apply(self.request, current_access=lambda: replace(self.access, visible=frozenset()))

    def test_reviewer_race(self):
        gate = threading.Barrier(2)
        def attempt(reviewer):
            req = dict(self.request, reviewer=reviewer)
            gate.wait(timeout=5)
            try:
                return self.apply(req, reviewer=reviewer)["changes"]
            except Reject as err:
                return err.code
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertCountEqual(list(pool.map(attempt, ["one", "two"])), [2, "stale_revision"])

    def test_revocation_before_second_append_rolls_back_first(self):
        access = self.access

        def revoke(position):
            nonlocal access
            if position == 0:
                access = replace(access, quarantined=frozenset({"D9"}))

        with self.assertRaisesRegex(Reject, "stale_scope_or_evidence"):
            self.apply(self.request, current_access=lambda: access, checkpoint=revoke)
        self.assertEqual(read_state(self.db, self.case), self.start)
        self.assertEqual(self.apply(self.request)["changes"], 2)
