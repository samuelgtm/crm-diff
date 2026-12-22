import json
import subprocess
import sys
from pathlib import Path

from tests.support import StagedCase


class CommandLine(StagedCase):
    def invoke(self, *args, expected=0):
        p = subprocess.run([sys.executable, "-B", "-m", "crm_reconcile", *args],
                           cwd=Path(__file__).resolve().parents[1],
                           text=True, encoding="utf-8", capture_output=True, timeout=30)
        self.assertEqual(p.returncode, expected, p.stderr)
        if expected in (2, 4, 5):
            self.assertEqual(p.stdout, "")
            self.assertNotIn("secret", p.stderr)
            self.assertNotIn("Traceback", p.stderr)
            return json.loads(p.stderr)
        self.assertEqual(p.stderr, "")
        return json.loads(p.stdout)

    def test_actual_worker_termination_on_both_sides_of_commit(self):
        for point, revision, changes in [("before-commit", 0, 1), ("after-commit", 1, 0)]:
            data = self.invoke("replay", "--interrupt", point, "--format", "json")
            self.assertEqual(data["revision_at_reopen"], revision)
            self.assertEqual(data["correction"]["changes"], changes)
            self.assertEqual(data["replay"]["changes"], 0)
            self.assertEqual(data["correction"]["receipt"], data["replay"]["receipt"])

    def test_direct_compare_and_reviewed_correction(self):
        db = self.root / "local.sqlite"
        args = ["--input", str(self.root), "--db", str(db)]
        decision = self.invoke("compare", *args, expected=3)
        self.assertEqual(len(decision["review"]), 1)
        self.assertFalse(db.exists())
        proposal = self.root / "proposal.json"
        outcome = self.invoke("propose", *args, "--deal", "D7", "--event-id", "one",
                              "--reviewer", "east", "--reason", "branch verified",
                              "--reviewed-at", "2026-07-01T09:00:00Z",
                              "--expires-at", "2026-07-01T12:00:00Z", "--output", str(proposal))
        self.assertEqual(outcome, {"status": "DRAFT", "approved": False, "changes": 0})
        apply_args = ["apply-local", *args, "--approval", str(proposal),
                      "--at", "2026-07-01T11:00:00Z"]
        self.assertEqual(self.invoke(*apply_args, expected=5)["error"], "approval_required")
        self.edit_json("proposal.json", lambda p: p.update(approved=True))
        self.assertEqual(self.invoke(*apply_args)["changes"], 1)
        self.assertEqual(self.invoke(*apply_args)["changes"], 0)
        self.assertEqual(self.invoke("compare", *args)["status"], "CLEAN")

    def test_incomplete_invalid_and_conflicting_are_distinct(self):
        self.assertEqual(self.invoke("validate")["status"], "VALID")
        self.assertEqual(self.invoke("explain", "--deal", "D7")["reason"], "BRANCH_MISMATCH")
        self.invoke("explain", "--deal", "secret@example.invalid", expected=2)
        self.invoke("secret", expected=2)
        self.edit_json("source/manifest.json", lambda v: v["pages"].update(complete=False))
        self.invoke("compare", "--input", str(self.root), expected=4)
        self.reset_case()
        self.edit_json("crosswalk.json", lambda v: v.update(revision=2))
        self.invoke("compare", "--input", str(self.root), expected=5)
        self.reset_case()
        self.replace("deals.csv", "18000.00", "secret")
        self.invoke("compare", "--input", str(self.root), expected=2)
