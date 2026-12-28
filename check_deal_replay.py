"""Offline regression checks for the frozen deal histories."""

from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from deal_replay import (EXPORT_SHA256, INPUT_SHA256, Reject, corpus,
                         validate_family, validate_input, verify)


class DealCases(unittest.TestCase):
    def setUp(self):
        self.data = corpus()
        self.first = self.data["families"][0]

    def test_all_inputs(self):
        verify(self.data)
        counts = Counter()
        for family in self.data["families"]:
            base = family["events"]
            cut = (family["id"], family["valid_at"], family["known_at"])
            validate_input(*cut, base[::-1])
            for variant in family["variants"]:
                # Each edit stands alone, even when two alternatives revise the same fact.
                validate_input(*cut, [variant["event"], *reversed(base)])
                required, forbidden = variant["required"], variant["forbidden"]
                self.assertEqual(len(required) + len(forbidden), 10)
                self.assertEqual(set(required) | set(forbidden), family["expected"].keys())
                counts.update(k.split(".")[1] for k in required)
                counts["unchanged"] += not required
        self.assertEqual(counts, dict(pricing=23, sso=14, forecast=41, task=44,
                                      outreach=22, unchanged=35))

    def test_east(self):
        base = self.first
        edit = base["variants"][0]
        row = edit["event"]
        self.assertEqual((base["events"][0]["value"], row["value"]), (12, 9))
        self.assertEqual(row["replaces"], base["events"][0]["id"])
        self.assertLess(row["valid_from"], base["valid_at"])
        self.assertEqual(row["recorded_at"], base["known_at"])
        self.assertEqual(edit["required"], ["East.forecast", "East.pricing", "East.task"])
        self.assertEqual(edit["expected"], base["expected"] | {
            "East.pricing": "REOPEN", "East.forecast": "PIPELINE", "East.task": "REPRICE"})
        protected = {"East.outreach": "HOLD", "East.sso": "KEEP", "Harbor.pricing": "KEEP"}
        for key, status in protected.items():
            self.assertEqual(edit["expected"][key], status)
            self.assertIn(key, edit["forbidden"])

    def test_malformed_events(self):
        for patch in (
            dict(id="other-a"), dict(id="seat-correction-1"), dict(revision=True), dict(revision=3),
            dict(replaces="seat-correction-2"), dict(replaces=None), dict(revision=1), dict(value=False),
            dict(value=0), dict(value=9.0), dict(office="Elsewhere"), dict(actor="Harbor-buyer"),
            dict(source="review"), dict(field="cost"), dict(extra=False),
            dict(valid_from="2027-02-29T00:00:00Z"), dict(valid_to="2027-01-02T00:00:00Z"),
            dict(recorded_at="2027-01-01T00:01:00Z"), dict(valid_from="2027-01-02"),
        ):
            with self.subTest(patch=patch), self.assertRaises(Reject):
                family = deepcopy(self.first)
                family["variants"][0]["event"].update(patch)
                validate_family(family)
        for patch in ({"seats": 2, "rate": 1}, {"seats": True, "rate": 1}, {"rate": 1}):
            with self.subTest(binding=patch), self.assertRaises(Reject):
                family = deepcopy(self.first)
                family["events"][7]["value"] = patch
                validate_family(family)

    def test_family_integrity(self):
        for mutate in (
            lambda f: f.update(known_at="yesterday"),
            lambda f: f.update(valid_at="2026-01-01T00:00:00Z"),
            lambda f: f["events"].pop(),
            lambda f: f["variants"].pop(),
            lambda f: f["variants"][0]["required"].clear(),
            lambda f: f["variants"][0]["forbidden"].pop(),
            lambda f: f["variants"][0]["expected"].update({"East.task": "SEND"}),
            lambda f: f["expected"].pop("East.pricing"),
            lambda f: f["variants"][0]["event"].update(recorded_at="2027-01-08T00:00:01Z"),
        ):
            with self.subTest(mutate=mutate), self.assertRaises(Reject):
                family = deepcopy(self.first)
                mutate(family)
                validate_family(family)
        repeated = deepcopy(self.first)
        first, second, _ = repeated["variants"]
        duplicate = dict(first["event"], id=second["id"])
        repeated["variants"][1] = dict(first, id=second["id"], event=duplicate)
        with self.assertRaisesRegex(Reject, "repeated_edit"):
            validate_family(repeated)
        self.data["families"][-1] = self.first
        with self.assertRaisesRegex(Reject, "input_ids"):
            verify(self.data)

    def test_pins_cover_data_and_answers(self):
        self.first["events"][0]["value"] = 13
        with self.assertRaisesRegex(Reject, "input_pin"):
            verify(self.data)
        self.first["events"][0]["value"] = 12
        self.first["variants"][0]["expected"]["East.task"] = "CHECK"
        with self.assertRaisesRegex(Reject, "export_pin"):
            verify(self.data)

    def test_cli(self):
        with TemporaryDirectory() as directory:
            def run(*args, code=0):
                cmd = [sys.executable, "-I", "-B", "-S", ROOT / "deal_replay.py", *args]
                result = subprocess.run(cmd, capture_output=True, cwd=directory, timeout=15)
                self.assertEqual(result.returncode, code, result.stderr)
                if code:
                    self.assertEqual(result.stdout, b"")
                    self.assertEqual(json.loads(result.stderr)["state"], "INVALID")
                else:
                    self.assertEqual(result.stderr, b"")
                return result.stdout

            raw = run("--export")
            self.assertEqual(raw, run("--export"))
            self.assertEqual(sha256(raw).hexdigest(), EXPORT_SHA256)
            self.assertEqual(json.loads(raw), self.data)
            path = Path(directory) / "deals.json"
            path.write_bytes(raw)
            summary = run("--check", path)
            self.assertEqual(summary, run())
            self.assertEqual(json.loads(summary)["input_sha256"], INPUT_SHA256)
            changed = raw.replace(b'"value":12}', b'"value":13}', 1)
            self.assertNotEqual(raw, changed)
            for bad in (b'{"x":1,"x":2}', b'{"x":NaN}', raw + b"\n", raw[:-1], changed):
                path.write_bytes(bad)
                run("--check", path, code=2)


if __name__ == "__main__":
    unittest.main()
