import csv
import json
import unittest
from decimal import Decimal

from crm_reconcile.baseline import EXAMPLE, compare_counts


def index(side, table, key):
    with (EXAMPLE / side / f"{table}.csv").open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    by_key = {r[key]: r for r in rows if r[key]}
    if len(rows) != len(by_key):
        raise ValueError("missing or duplicate stable key")
    return by_key


class TruthTable(unittest.TestCase):
    def test_a_balanced_import_sends_one_deal_to_the_wrong_branch(self):
        expected = json.loads((EXAMPLE / "expected.json").read_text())
        blind = compare_counts()
        self.assertTrue(blind["agrees"])
        self.assertEqual(blind["source"]["counts"], expected["counts"])
        self.assertEqual(blind["staged"]["open_cents"], {"USD": 3_000_000})
        for table, key in [("accounts", "branch_id"), ("contacts", "contact_id")]:
            self.assertEqual(index("source", table, key), index("staged", table, key))

        source = index("source", "deals", "deal_id")
        staged = index("staged", "deals", "deal_id")
        contacts = index("staged", "contacts", "contact_id")
        self.assertEqual(set(source), set(staged))
        wrong = []
        for key, row in source.items():
            target = staged[key]
            self.assertEqual(row["branch_id"], contacts[row["contact_id"]]["branch_id"])
            if row["branch_id"] != target["branch_id"]:
                self.assertNotEqual(target["branch_id"], contacts[target["contact_id"]]["branch_id"])
                wrong.append([key, row["branch_id"], target["branch_id"],
                              int(Decimal(row["amount"]) * 100)])
        self.assertEqual(wrong, expected["wrong_edges"])
        self.assertEqual(wrong, [["D7", "E", "W", 1_800_000]])
