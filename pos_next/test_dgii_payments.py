"""Tests for the POS integration with dgii_encf payment classifications."""

import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from pos_next.api import dgii_payments


class TestDgiiPaymentClassification(unittest.TestCase):
	def setUp(self):
		self.mapping_lookup = Mock(return_value="Efectivo")
		self.fake_frappe = SimpleNamespace(
			db=SimpleNamespace(get_value=self.mapping_lookup),
			get_installed_apps=Mock(return_value=["dgii_encf"]),
			get_meta=Mock(return_value=SimpleNamespace(has_field=Mock(return_value=True))),
			throw=Mock(side_effect=RuntimeError("Configure a valid DGII payment method")),
		)

	def test_mode_mapping_reads_the_dgii_encf_field(self):
		with patch.object(dgii_payments, "frappe", self.fake_frappe):
			method = dgii_payments.get_mode_of_payment_dgii_method("Cash")

		self.assertEqual(method, "Efectivo")
		self.mapping_lookup.assert_called_once_with(
			"Mode of Payment", "Cash", "dgii_encf_payment_method"
		)

	def test_pos_payment_row_snapshots_the_canonical_mapping(self):
		payment = {"mode_of_payment": "Cash", "amount": 25}
		invoice = {"dgii_ecf_type": "32", "payments": [payment]}

		with patch.object(dgii_payments, "frappe", self.fake_frappe):
			dgii_payments.apply_sales_invoice_payment_classifications(invoice)

		self.assertEqual(payment["dgii_encf_payment_method"], "Efectivo")
		self.assertNotIn("dgii_payment_method", payment)

	def test_mixed_pos_payment_rows_use_each_configured_classification(self):
		self.mapping_lookup.side_effect = ["Efectivo", "Transferencia"]
		payments = [
			{"mode_of_payment": "Cash", "amount": 25},
			{"mode_of_payment": "Bank Transfer", "amount": 75},
		]
		invoice = {"dgii_ecf_type": "32", "payments": payments}

		with patch.object(dgii_payments, "frappe", self.fake_frappe):
			dgii_payments.apply_sales_invoice_payment_classifications(invoice)

		self.assertEqual(
			[payment["dgii_encf_payment_method"] for payment in payments],
			["Efectivo", "Transferencia"],
		)
		self.assertEqual(self.mapping_lookup.call_count, 2)

	def test_fiscal_invoice_rejects_missing_payment_mapping(self):
		self.mapping_lookup.return_value = None
		payment = {"mode_of_payment": "Cash", "amount": 25}
		invoice = {"dgii_ecf_type": "31", "payments": [payment]}

		with (
			patch.object(dgii_payments, "frappe", self.fake_frappe),
			patch.object(dgii_payments, "_", side_effect=lambda message: message),
			self.assertRaisesRegex(RuntimeError, "Configure a valid DGII payment method"),
		):
			dgii_payments.apply_sales_invoice_payment_classifications(invoice)

	def test_later_payment_entry_keeps_the_technical_snapshot(self):
		payment_entry = {"mode_of_payment": "Cash"}
		invoice = {"dgii_ecf_type": "32"}

		with patch.object(dgii_payments, "frappe", self.fake_frappe):
			method = dgii_payments.apply_payment_entry_classification(payment_entry, invoice)

		self.assertEqual(method, "Efectivo")
		self.assertEqual(payment_entry["dgii_payment_method"], "Efectivo")
		self.mapping_lookup.assert_called_once_with(
			"Mode of Payment", "Cash", "dgii_encf_payment_method"
		)


if __name__ == "__main__":
	unittest.main()