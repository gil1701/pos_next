# Copyright (c) 2026, BrainWise and contributors
# For license information, please see license.txt

import unittest
from unittest.mock import MagicMock, patch

from pos_next.api import invoices


class TestInvoiceDraftRecovery(unittest.TestCase):
	def test_recreates_a_missing_draft_without_stale_identity_fields(self):
		invoice_data = {
			"doctype": "Sales Invoice",
			"name": "ACC-SINV-2026-00001",
			"modified": "2026-12-10 21:00:00",
			"creation": "2026-12-10 20:59:00",
			"customer": "Walk-in Customer",
			"items": [{"item_code": "ITEM-001", "qty": 1}],
		}
		new_draft = MagicMock()

		with (
			patch.object(invoices.frappe.db, "exists", return_value=False) as exists,
			patch.object(invoices.frappe, "get_doc", return_value=new_draft) as get_doc,
		):
			result = invoices._load_or_create_invoice_doc(invoice_data, "Sales Invoice")

		exists.assert_called_once_with("Sales Invoice", "ACC-SINV-2026-00001")
		get_doc.assert_called_once_with(
			{
				"doctype": "Sales Invoice",
				"customer": "Walk-in Customer",
				"items": [{"item_code": "ITEM-001", "qty": 1}],
			}
		)
		self.assertIs(result, new_draft)

	def test_updates_an_existing_draft_by_its_name(self):
		invoice_data = {
			"doctype": "Sales Invoice",
			"name": "ACC-SINV-2026-00001",
			"customer": "Walk-in Customer",
		}
		existing_draft = MagicMock()

		with (
			patch.object(invoices.frappe.db, "exists", return_value=True) as exists,
			patch.object(invoices.frappe, "get_doc", return_value=existing_draft) as get_doc,
		):
			result = invoices._load_or_create_invoice_doc(invoice_data, "Sales Invoice")

		exists.assert_called_once_with("Sales Invoice", "ACC-SINV-2026-00001")
		get_doc.assert_called_once_with("Sales Invoice", "ACC-SINV-2026-00001")
		existing_draft.update.assert_called_once_with(invoice_data)
		self.assertIs(result, existing_draft)