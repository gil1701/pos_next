# Copyright (c) 2026, BrainWise and contributors
# For license information, please see license.txt

import unittest
from unittest.mock import MagicMock, patch

from pos_next.api import quotations


class TestQuotationHelpers(unittest.TestCase):
	@patch.object(quotations.frappe.db, "exists", return_value=True)
	def test_normalizes_cart_lines_for_erpnext(self, exists):
		items = quotations._normalize_items(
			[
				{
					"item_code": "ITEM-001",
					"quantity": 2,
					"rate": 50,
					"price_list_rate": 60,
					"uom": "Unit",
					"is_rate_manually_edited": 1,
					"original_rate": 60,
				}
			]
		)

		self.assertEqual(len(items), 1)
		self.assertEqual(items[0]["qty"], 2)
		self.assertEqual(items[0]["rate"], 50)
		self.assertEqual(items[0]["price_list_rate"], 60)
		self.assertEqual(items[0]["is_rate_manually_edited"], 1)
		exists.assert_called_once_with("Item", "ITEM-001")

	@patch.object(quotations.frappe.db, "exists", return_value=True)
	def test_rejects_non_positive_quantity(self, exists):
		with self.assertRaises(Exception):
			quotations._normalize_items([{"item_code": "ITEM-001", "qty": 0, "rate": 1}])

	@patch.object(quotations.frappe.db, "exists", return_value=True)
	def test_rejects_negative_rate(self, exists):
		with self.assertRaises(Exception):
			quotations._normalize_items([{"item_code": "ITEM-001", "qty": 1, "rate": -1}])

	def test_conversion_marker_is_stable(self):
		self.assertEqual(
			quotations._quotation_invoice_marker("QTN-0001"),
			"[POS_NEXT_QUOTATION:QTN-0001]",
		)

	def test_cancels_an_active_quotation_for_the_accessible_company(self):
		quotation = MagicMock()
		quotation.name = "QTN-0001"
		quotation.company = "Test Company"
		quotation.quotation_to = "Customer"
		quotation.docstatus = 1
		quotation.status = "Open"
		profile = MagicMock(company="Test Company")

		with (
			patch.object(quotations, "_get_accessible_profile", return_value=profile),
			patch.object(quotations.frappe.db, "exists", return_value=True),
			patch.object(quotations.frappe.db, "get_value"),
			patch.object(quotations.frappe, "get_doc", return_value=quotation),
			patch.object(quotations, "_find_existing_invoice", return_value=None),
		):
			result = quotations.delete_quotation("QTN-0001", "Test POS Profile")

		self.assertTrue(quotation.flags.ignore_permissions)
		quotation.cancel.assert_called_once_with()
		self.assertEqual(result, {"name": "QTN-0001", "status": "Open"})

	def test_rejects_deleting_a_quotation_with_a_pos_invoice(self):
		quotation = MagicMock()
		quotation.name = "QTN-0001"
		quotation.company = "Test Company"
		quotation.quotation_to = "Customer"
		quotation.docstatus = 1
		quotation.status = "Open"

		with (
			patch.object(
				quotations, "_get_accessible_profile", return_value=MagicMock(company="Test Company")
			),
			patch.object(quotations.frappe.db, "exists", return_value=True),
			patch.object(quotations.frappe.db, "get_value"),
			patch.object(quotations.frappe, "get_doc", return_value=quotation),
			patch.object(
				quotations,
				"_find_existing_invoice",
				return_value={"name": "SINV-0001", "docstatus": 0},
			),
		):
			with self.assertRaises(Exception):
				quotations.delete_quotation("QTN-0001", "Test POS Profile")

		quotation.cancel.assert_not_called()

	def test_rejects_deleting_a_quotation_from_another_company(self):
		quotation = MagicMock()
		quotation.name = "QTN-0001"
		quotation.company = "Another Company"
		quotation.quotation_to = "Customer"
		quotation.docstatus = 1
		quotation.status = "Open"

		with (
			patch.object(
				quotations, "_get_accessible_profile", return_value=MagicMock(company="Test Company")
			),
			patch.object(quotations.frappe.db, "exists", return_value=True),
			patch.object(quotations.frappe.db, "get_value"),
			patch.object(quotations.frappe, "get_doc", return_value=quotation),
		):
			with self.assertRaises(Exception):
				quotations.delete_quotation("QTN-0001", "Test POS Profile")

		quotation.cancel.assert_not_called()