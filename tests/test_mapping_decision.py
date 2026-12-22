"""A deliberately weak comparator with independent, explicit expectations."""

import itertools
import unittest
from decimal import localcontext

from crm_reconcile.inputs import Reject, headers, money


class MappingDecision(unittest.TestCase):
    def test_first_compatible_word_loses_under_permutation(self):
        labels = ["Contact Name", "Company Name", "Industry Code", "Postal Code"]
        errors = []
        for order in itertools.permutations(labels):
            expected = ["Company Name", "Postal Code"]
            weak = [next(c for c in order if word in c) for word in ("Name", "Code")]
            errors.append(sum(a != b for a, b in zip(expected, weak, strict=True)))
            actual = headers(list(order), ("company", "postal_code"))
            self.assertEqual([(h.source, h.column, h.rule) for h in actual], [
                ("Company Name", order.index("Company Name") + 1, "alias"),
                ("Postal Code", order.index("Postal Code") + 1, "canonical"),
            ])
        self.assertEqual([errors.count(i) for i in range(3)], [6, 12, 6])

    def test_a_shared_word_is_insufficient_even_with_a_matching_row_count(self):
        for order in itertools.permutations(["Contact Name", "Industry Code", "Postal Code"]):
            with self.assertRaisesRegex(Reject, "missing_header"):
                headers(list(order), ("company", "postal_code"))

    def test_each_cent_survives_a_callers_decimal_precision(self):
        with localcontext() as context:
            context.prec = 4
            for raw, expected in [
                ("0", 0), ("0.00", 0), ("000001.2", 120), ("123456.78", 12_345_678),
                ("999999999999.99", 99_999_999_999_999),
            ]:
                self.assertEqual(money(raw, "USD"), expected)
            for raw in ["1000000000000.00", "0.001", "123.456,78", "1_234", "+1"]:
                with self.assertRaisesRegex(Reject, "invalid_amount"):
                    money(raw, "USD")
