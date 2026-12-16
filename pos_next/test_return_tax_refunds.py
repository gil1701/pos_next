import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from frappe import _dict

from pos_next.api.invoices import _build_item_tax_map
from pos_next import return_tax
from pos_next.return_tax import apply_late_return_itbis_exclusion, can_refund_itbis


class FakeInvoice:
	def __init__(self, **values):
		self.__dict__.update(values)
		self.tax_calculations = 0

	def get(self, fieldname, default=None):
		return getattr(self, fieldname, default)

	def set(self, fieldname, value):
		setattr(self, fieldname, value)

	def calculate_taxes_and_totals(self):
		self.tax_calculations += 1


class TestReturnTaxRefunds(unittest.TestCase):
	def test_tax_row_without_item_wise_detail_still_supplies_item_tax(self):
		taxes = [
			{
				"account_head": "ITBIS - IE",
				"rate": 18,
				"tax_amount": -243,
				"item_wise_tax_detail": None,
			}
		]
		items = [
			{
				"name": "original-item-row",
				"item_code": "1",
				"qty": -1,
				"amount": -1350,
				"net_amount": -1350,
				"item_tax_rate": '{"ITBIS - IE": 18}',
			}
		]

		tax_map = _build_item_tax_map(taxes, items)

		self.assertEqual(tax_map["original-item-row"], 243)

	def test_itbis_credit_is_allowed_through_day_30_only(self):
		self.assertTrue(can_refund_itbis("2026-12-31", "2026-12-01"))
		self.assertFalse(can_refund_itbis("2027-01-01", "2026-12-01"))

	def test_itbis_decision_rejects_a_return_date_before_the_original(self):
		with self.assertRaisesRegex(ValueError, "posterior"):
			can_refund_itbis("2026-11-30", "2026-12-01")

	def test_itbis_decision_rejects_missing_dates(self):
		with self.assertRaisesRegex(ValueError, "fecha"):
			can_refund_itbis(None, "2026-12-01")

	def test_late_return_uses_original_ecf_issue_date_and_return_posting_date(self):
		original = FakeInvoice(
			name="INV-1",
			posting_date="2026-12-01",
			taxes=[{"account_head": "ITBIS - IE", "tax_amount": 243}],
			items=[],
		)
		return_invoice = FakeInvoice(
			is_return=1,
			return_against="INV-1",
			company="Company DR",
			posting_date="2027-01-20",
			items=[],
			taxes=[],
		)
		fake_frappe = SimpleNamespace(
			db=SimpleNamespace(
				get_value=Mock(return_value="Dominican Republic"),
				exists=Mock(return_value=True),
			),
			get_cached_doc=Mock(return_value=original),
			get_all=Mock(return_value=[_dict(issue_date="2026-12-20")]),
		)

		with patch.object(return_tax, "frappe", fake_frappe):
			changed = apply_late_return_itbis_exclusion(return_invoice)

		self.assertTrue(changed)

	def test_late_return_removes_itbis_and_keeps_discounted_item_price(self):
		original = FakeInvoice(
			posting_date="2026-12-01",
			taxes=[
				{
					"account_head": "ITBIS - IE",
					"description": "ITBIS @ 18%",
					"included_in_print_rate": 1,
					"tax_amount": 243,
					"item_wise_tax_detail": None,
				}
			],
			items=[
				_dict(
					{
						"name": "original-item-row",
						"item_code": "ITEM-1",
						"qty": 1,
						"rate": 1593,
						"net_rate": 1350,
						"amount": 1593,
						"net_amount": 1350,
						"item_tax_rate": '{"ITBIS - IE": 18}',
					}
				),
			],
		)
		return_invoice = FakeInvoice(
			is_return=1,
			return_against="INV-1",
			company="Company DR",
			posting_date="2026-12-31",
			items=[
				_dict(
					{
						"sales_invoice_item": "original-item-row",
						"item_code": "ITEM-1",
						"qty": -1,
						"rate": 1593,
						"price_list_rate": 1593,
					}
				)
			],
			taxes=[{"account_head": "ITBIS - IE", "tax_amount": -243}],
			taxes_and_charges="ITBIS Template",
		)

		fake_frappe = SimpleNamespace(
			db=SimpleNamespace(get_value=Mock(return_value="Dominican Republic")),
			get_cached_doc=Mock(return_value=original),
		)
		with (
			patch.object(return_tax, "frappe", fake_frappe),
		):
			changed = apply_late_return_itbis_exclusion(return_invoice)

		self.assertTrue(changed)
		self.assertEqual(return_invoice.items[0].rate, 1350)
		self.assertEqual(return_invoice.taxes, [])
		self.assertIsNone(return_invoice.taxes_and_charges)
		self.assertEqual(return_invoice.tax_calculations, 1)


if __name__ == "__main__":
	unittest.main()