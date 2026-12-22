import json
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

from crm_reconcile.cli import TRIAL_TIME
from crm_reconcile.comparison import Case, compare
from crm_reconcile.inputs import Reject, read_json
from crm_reconcile.journal import apply_local, draft, read_state
from tests.support import StagedCase


class ReviewJournal(StagedCase):
    def setUp(self):
        super().setUp()
        self.db = self.root / "decisions.sqlite"
        self.case = Case.load(self.root)
        self.request = read_json(self.root / "reviewed-correction.json")

    def apply(self, **changes):
        return apply_local(self.db, self.case, {**self.request, **changes}, TRIAL_TIME)

    def state(self):
        return read_state(self.db, self.case)

    def test_draft_does_not_touch_database_and_cannot_apply_itself(self):
        proposal = draft(self.case, self.state(), "D7", "proposal", "operator", "Check branch",
                         "2026-07-01T09:00:00Z", "2026-07-02T00:00:00Z")
        self.assertFalse(proposal["approved"])
        self.assertFalse(self.db.exists())
        with self.assertRaisesRegex(Reject, "approval_required"):
            apply_local(self.db, self.case, proposal, TRIAL_TIME)
        self.assertEqual(self.state().revision, 0)

    def test_identity_window_and_decision_are_bound(self):
        changes = [
            {"expected_revision": 1}, {"expected_revision": False}, {"workspace": "other"},
            {"snapshot": "wrong"}, {"policy": "older"}, {"crosswalk_revision": 2},
            {"from_branch": "E"}, {"to_branch": "Q"}, {"action": "restore"},
            {"approved": 1}, {"reviewer": ""}, {"reason": ""},
            {"extra": "trust me"}, {"deal": "D8"}, {"schema": "correction/2"},
            {"reviewed_at": "2026-07-01T11:00:00Z"}, {"expires_at": TRIAL_TIME},
        ]
        for mutation in changes:
            with self.subTest(mutation=mutation), self.assertRaises(Reject):
                self.apply(**mutation)
        self.assertEqual(self.state().revision, 0)

    def test_idempotency_conflict_and_expired_receipt_lookup(self):
        first = self.apply()
        retry = apply_local(self.db, self.case, self.request, "2027-01-01T00:00:00Z")
        self.assertEqual(first["receipt"], retry["receipt"])
        self.assertEqual((first["changes"], retry["changes"]), (1, 0))
        with self.assertRaisesRegex(Reject, "event_conflict"):
            self.apply(reason="new evidence")
        with self.assertRaisesRegex(Reject, "stale_revision"):
            self.apply(event_id="second")
        self.assertEqual(self.state().revision, 1)

    def test_two_readers_race_for_one_revision(self):
        barrier = threading.Barrier(2)

        def compete(event):
            barrier.wait(timeout=5)
            try:
                return self.apply(event_id=event)["changes"]
            except Reject as exc:
                return exc.code

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(compete, ["one", "two"]))
        self.assertCountEqual(outcomes, [1, "stale_revision"])
        self.assertEqual(self.state().revision, 1)

    def test_same_id_concurrent_is_a_replay(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = [f.result() for f in [pool.submit(self.apply), pool.submit(self.apply)]]
        self.assertEqual(results[0]["receipt"], results[1]["receipt"])
        self.assertCountEqual([r["changes"] for r in results], [1, 0])

    def test_prior_version_restored_by_new_review_preserves_both_decisions(self):
        first = self.apply()
        self.assertEqual(self.state().changes, {"D7": "E"})
        proposal = draft(self.case, self.state(), "D7", "undo-017", "reviewer-two",
                         "Restore original pending a second check.", TRIAL_TIME,
                         "2026-07-01T11:00:00Z", restore=first["receipt"]["event_id"])
        proposal["approved"] = True
        result = apply_local(self.db, self.case, proposal, TRIAL_TIME)
        self.assertEqual(result["receipt"]["revision"], 2)
        self.assertEqual(self.state().changes, {"D7": "W"})
        self.assertEqual(compare(self.case, self.state().changes), compare(self.case))
        self.assertEqual(self.apply()["changes"], 0)
        self.assertEqual(self.state().revision, 2)
        with self.assertRaisesRegex(Reject, "restore_superseded"):
            draft(self.case, self.state(), "D7", "undo-again", "reviewer", "stale", TRIAL_TIME,
                  "2026-07-01T11:00:00Z", restore=first["receipt"]["event_id"])
        with closing(sqlite3.connect(self.db)) as db:
            original = db.execute("SELECT approval FROM corrections WHERE revision=1").fetchone()[0]
        self.assertEqual(json.loads(original), self.request)

    def test_changed_source_cannot_reuse_accepted_approval(self):
        self.apply()
        self.replace("accounts.csv", "00104", "00200", "source")
        changed = Case.load(self.root)
        with self.assertRaisesRegex(Reject, "different_snapshot"):
            apply_local(self.db, changed, self.request, TRIAL_TIME)
        with self.assertRaisesRegex(Reject, "different_snapshot"):
            read_state(self.db, changed)

    def test_unrelated_database_is_never_adopted(self):
        with closing(sqlite3.connect(self.db)) as db:
            db.execute("CREATE TABLE unrelated(v TEXT)")
        with self.assertRaisesRegex(Reject, "wrong_database"):
            self.apply()
        with closing(sqlite3.connect(self.db)) as db:
            names = db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        self.assertEqual(names, [("unrelated",)])
