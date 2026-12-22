import itertools
import unittest

from crm_reconcile.inputs import (
    TABLES, Manifest, Reject, headers, load_pair, load_snapshot, money, read_json,
)
from tests.support import StagedCase


class Mapping(unittest.TestCase):
    def test_all_24_permutations_and_exact_locations(self):
        columns = ["Contact Name", "Company Name", "Industry Code", "Postal Code"]
        for order in itertools.permutations(columns):
            with self.subTest(order=order):
                a, b = headers(list(order), ("company", "postal_code"))
                self.assertEqual((a.source, a.rule), ("Company Name", "alias"))
                self.assertEqual((b.source, b.rule), ("Postal Code", "canonical"))
                self.assertEqual(order[a.column-1], "Company Name")
                self.assertEqual(order[b.column-1], "Postal Code")

    def test_rank_canonical_before_alias_and_ignore_irrelevant_extensions(self):
        a, b = headers(["Company Name", " ZIP ", "ＣＯＭＰＡＮＹ", "Industry Code"],
                       ("company", "postal_code"))
        self.assertEqual((a.column, a.rule), (3, "canonical"))
        self.assertEqual((b.column, b.rule), (2, "alias"))

    def test_no_substrings_duplicate_normalizations_or_tie_break_by_position(self):
        for names, required, code in [
            (["Contact Name"], "company", "missing_header"),
            (["Industry Code"], "postal_code", "missing_header"),
            (["company", " COMPANY "], "company", "duplicate_header"),
            (["Company Name", "Account Name"], "company", "ambiguous_header"),
            (["postcode", "zip"], "postal_code", "ambiguous_header"),
            (["", "zip"], "postal_code", "empty_header"),
        ]:
            with self.subTest(names=names), self.assertRaisesRegex(Reject, code):
                headers(names, (required,))

    def test_exact_integer_cents(self):
        self.assertEqual(money("10.5", "EUR"), 1050)
        self.assertEqual(money("0.01", "GBP"), 1)
        for bad in ["1e9", "$2", "1,000", "0.009", "", "NaN", "-9", " 3", "2.", "１２"]:
            with self.subTest(bad=bad), self.assertRaises(Reject):
                money(bad, "USD")
        for currency in ("JPY", "BHD", "usd", "DOG", ""):
            with self.assertRaises(Reject):
                money("0.01", currency)


class Ingestion(StagedCase):
    def test_opaque_keys_scope_bom_newline_and_quotes(self):
        self.replace("accounts.csv", "branch_id", "\ufeffbranch_id")
        self.replace("accounts.csv", "Alder Supply, East", 'Alder ""Blue"",\nEast')
        self.replace("deals.csv", "D7,", "0007,")
        source, staged = load_pair(self.root)
        self.assertEqual(staged.accounts["E"].company, 'Alder "Blue",\nEast')
        self.assertEqual(staged.accounts["E"].postal_code, "00104")
        self.assertIn("0007", staged.deals)
        self.assertNotEqual(staged.external_key("deals", "0007"), source.external_key("deals", "0007"))

    def test_permutations_do_not_change_content(self):
        before = load_snapshot(self.root / "staged")
        for table in TABLES:
            path = self.root / "staged" / f"{table}.csv"
            header, *rows = path.read_text(encoding="utf-8").splitlines()
            path.write_text("\n".join([header] + rows[::-1]), encoding="utf-8")
        self.replace("deals.csv", "deal_id", "Opportunity ID")
        after = load_snapshot(self.root / "staged")
        self.assertEqual(before.fingerprint(), after.fingerprint())
        self.assertEqual(after.mapping["deals"][0].source, "Opportunity ID")

    def test_bad_data_at_any_boundary_blocks_promotion(self):
        for filename, old, new, code in [
            ("deals.csv", "D7,", "D8,", "duplicate_identity"),
            ("deals.csv", "D7,", ",", "invalid_identifier"),
            ("deals.csv", "D7,", "D7,X,", "wrong_column_count"),
            ("deals.csv", "P1,", "P9,", "missing_contact"),
            ("deals.csv", "USD", "JPY", "unsupported_currency"),
            ("deals.csv", "18000.00", "18000.000", "invalid_amount"),
            ("deals.csv", "open,", "gone,", "unknown_stage"),
            ("deals.csv", "2026-06-03", "03/06/26", "invalid_business_date"),
            ("deals.csv", "2026-06-03", "2026-07-01", "invalid_business_date"),
            ("contacts.csv", "P1,E", "P1,UNLISTED", "missing_branch"),
            ("accounts.csv", '"Alder Supply, East"', '"Alder Supply, East', "bad_quoting"),
            ("accounts.csv", "Quarry Lane", 'Quarry "Lane', "bad_quoting"),
            ("accounts.csv", '"Alder Supply, East"', '"Alder"s', "bad_quoting"),
            ("accounts.csv", "E,ALDER", "E,E", "parent_is_branch"),
        ]:
            with self.subTest(code=code):
                self.reset_case()
                self.replace(filename, old, new)
                with self.assertRaisesRegex(Reject, code):
                    load_pair(self.root)

    def test_incomplete_incomparable_and_structurally_invalid_manifests(self):
        for edit, status in [
            (lambda m: m["pages"].update(expected=2), 4),
            (lambda m: m["pages"].update(complete=False), 4),
            (lambda m: m["pages"].update(received=True), 2),
            (lambda m: m.update(population="delta"), 4),
            (lambda m: m["counts"].update(contacts=4), 4),
            (lambda m: m.update(workspace="other"), 4),
            (lambda m: m.update(scope="filtered"), 4),
            (lambda m: m.update(cutoff="2026-06-29T23:59:59Z"), 4),
            (lambda m: m.update(timezone="US/Central"), 2),
            (lambda m: m.update(currency_scale=3), 2),
            (lambda m: m.update(mapping_revision=4), 4),
            (lambda m: m.update(schema="snapshot/2"), 2),
            (lambda m: m.update(extra=True), 2),
            (lambda m: m.pop("batch"), 2),
        ]:
            self.reset_case()
            self.edit_json("staged/manifest.json", edit)
            with self.assertRaises(Reject) as caught:
                load_pair(self.root)
            self.assertEqual(caught.exception.status, status)

    def test_duplicate_json_keys_and_nonfinite_values_fail(self):
        path = self.root / "source/manifest.json"
        for data in ('{"batch":1,"batch":2}', '{"pages":NaN}', '{"pages":[]}', '1', '[]'):
            path.write_text(data)
            with self.assertRaises(Reject):
                Manifest.from_json(read_json(path))
