import unittest
from types import SimpleNamespace
from unittest.mock import patch

from pos_next.api.sales_invoice_hooks import validate_pos_invoice_shift


def _raise_runtime_error(message, *args, **kwargs):
	raise RuntimeError(str(message))


class TestPOSInvoiceShiftValidation(unittest.TestCase):
	def setUp(self):
		self.invoice = {
			"is_pos": 1,
			"pos_profile": "POS-1",
			"posa_pos_opening_shift": "SHIFT-1",
		}

	@patch("pos_next.api.sales_invoice_hooks.frappe.db.get_value")
	@patch("pos_next.api.sales_invoice_hooks.frappe.session")
	def test_accepts_invoice_for_cashiers_open_shift(self, mock_session, mock_get_value):
		mock_session.user = "cashier@example.com"
		mock_get_value.return_value = SimpleNamespace(
			name="SHIFT-1",
			user="cashier@example.com",
			status="Open",
			docstatus=1,
			pos_profile="POS-1",
			pos_closing_shift=None,
		)

		validate_pos_invoice_shift(self.invoice)

		mock_get_value.assert_called_once_with(
			"POS Opening Shift",
			"SHIFT-1",
			["name", "user", "status", "docstatus", "pos_profile", "pos_closing_shift"],
			as_dict=True,
			for_update=True,
		)

	@patch("pos_next.api.sales_invoice_hooks.frappe.throw", side_effect=_raise_runtime_error)
	def test_requires_opening_shift(self, _mock_throw):
		self.invoice["posa_pos_opening_shift"] = None

		with self.assertRaisesRegex(RuntimeError, "open POS shift is required"):
			validate_pos_invoice_shift(self.invoice)

	@patch("pos_next.api.sales_invoice_hooks.frappe.throw", side_effect=_raise_runtime_error)
	@patch("pos_next.api.sales_invoice_hooks.frappe.db.get_value")
	def test_rejects_closed_opening_shift(self, mock_get_value, _mock_throw):
		mock_get_value.return_value = SimpleNamespace(
			name="SHIFT-1",
			user="cashier@example.com",
			status="Closed",
			docstatus=1,
			pos_profile="POS-1",
			pos_closing_shift="CLOSING-1",
		)

		with self.assertRaisesRegex(RuntimeError, "shift is no longer open"):
			validate_pos_invoice_shift(self.invoice)

	@patch("pos_next.api.sales_invoice_hooks.frappe.throw", side_effect=_raise_runtime_error)
	@patch("pos_next.api.sales_invoice_hooks.frappe.db.get_value")
	@patch("pos_next.api.sales_invoice_hooks.frappe.session")
	def test_rejects_another_users_shift(self, mock_session, mock_get_value, _mock_throw):
		mock_session.user = "cashier@example.com"
		mock_get_value.return_value = SimpleNamespace(
			name="SHIFT-1",
			user="other@example.com",
			status="Open",
			docstatus=1,
			pos_profile="POS-1",
			pos_closing_shift=None,
		)

		with self.assertRaisesRegex(RuntimeError, "your own open POS shift"):
			validate_pos_invoice_shift(self.invoice)

	@patch("pos_next.api.sales_invoice_hooks.frappe.throw", side_effect=_raise_runtime_error)
	@patch("pos_next.api.sales_invoice_hooks.frappe.db.get_value")
	@patch("pos_next.api.sales_invoice_hooks.frappe.session")
	def test_rejects_profile_mismatch(self, mock_session, mock_get_value, _mock_throw):
		mock_session.user = "cashier@example.com"
		mock_get_value.return_value = SimpleNamespace(
			name="SHIFT-1",
			user="cashier@example.com",
			status="Open",
			docstatus=1,
			pos_profile="POS-2",
			pos_closing_shift=None,
		)

		with self.assertRaisesRegex(RuntimeError, "does not belong to the selected POS Profile"):
			validate_pos_invoice_shift(self.invoice)

	def test_does_not_change_non_pos_invoice_validation(self):
		validate_pos_invoice_shift({"is_pos": 0})