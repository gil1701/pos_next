"""Regression tests for DGII payment classification in the POS payment flows."""

import ast
import os
import subprocess
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from pos_next.api import dgii_payments


class TestDgiiPaymentClassification(unittest.TestCase):
	def setUp(self):
		self.fake_frappe = SimpleNamespace(
			get_installed_apps=Mock(return_value=["frappe", "erpnext", "dgii_encf", "pos_next"]),
			get_meta=Mock(),
			throw=Mock(),
			db=SimpleNamespace(get_value=Mock()),
		)

		def get_meta(doctype):
			meta = Mock()
			meta.has_field.side_effect = lambda fieldname: (
				(fieldname == dgii_payments.MODE_OF_PAYMENT_FIELD)
				if doctype == "Mode of Payment"
				else (fieldname == dgii_payments.INVOICE_PAYMENT_FIELD)
				if doctype == "Sales Invoice Payment"
				else False
			)
			return meta

		self.fake_frappe.get_meta.side_effect = get_meta
		self.fake_frappe.throw.side_effect = lambda message, **kwargs: (_ for _ in ()).throw(
			ValueError(message)
		)
		self.fake_frappe.db.get_value.side_effect = lambda doctype, name, fieldname: {
			"Cash": "Efectivo",
			"Card": "Tarjeta de crédito",
			"Debit Card": "Tarjeta de débito",
			"Bank Transfer": "Transferencia",
			"Gift Certificate": "Bono o certificado de regalo",
		}.get(name)
		self.frappe_patch = patch.object(dgii_payments, "frappe", self.fake_frappe)
		self.frappe_patch.start()
		self.addCleanup(self.frappe_patch.stop)
		self.translation_patch = patch.object(dgii_payments, "_", side_effect=lambda message: message)
		self.translation_patch.start()
		self.addCleanup(self.translation_patch.stop)

	def test_cash_payment_keeps_amount_and_gets_explicit_classification(self):
		invoice = {
			"name": "SINV-TEST-1",
			"is_pos": 1,
			"dgii_ecf_type": "32",
			"grand_total": 100,
			"outstanding_amount": 0,
			"payments": [{"mode_of_payment": "Cash", "amount": 100}],
		}

		dgii_payments.apply_sales_invoice_payment_classifications(invoice)

		self.assertEqual(invoice["payments"][0]["amount"], 100)
		self.assertEqual(invoice["payments"][0]["dgii_encf_payment_method"], "Efectivo")
		self.assertEqual(invoice["grand_total"], 100)

	def test_mixed_payments_keep_individual_amounts_and_categories(self):
		invoice = {
			"is_pos": 1,
			"dgii_ecf_type": "31",
			"payments": [
				{"mode_of_payment": "Cash", "amount": 25},
				{"mode_of_payment": "Card", "amount": 50},
				{"mode_of_payment": "Bank Transfer", "amount": 25},
			],
		}

		dgii_payments.apply_sales_invoice_payment_classifications(invoice)

		self.assertEqual(
			[(row["amount"], row["dgii_encf_payment_method"]) for row in invoice["payments"]],
			[
				(25, "Efectivo"),
				(50, "Tarjeta de crédito"),
				(25, "Transferencia"),
			],
		)
		category_totals = {}
		for row in invoice["payments"]:
			category_totals[row["dgii_encf_payment_method"]] = (
				category_totals.get(row["dgii_encf_payment_method"], 0) + row["amount"]
			)
		self.assertEqual(category_totals, {"Efectivo": 25, "Tarjeta de crédito": 50, "Transferencia": 25})

	def test_partial_payment_keeps_only_collected_amount_and_credit_balance(self):
		invoice = {
			"is_pos": 1,
			"dgii_ecf_type": "32",
			"grand_total": 100,
			"paid_amount": 40,
			"outstanding_amount": 60,
			"payments": [{"mode_of_payment": "Debit Card", "amount": 40}],
		}

		dgii_payments.apply_sales_invoice_payment_classifications(invoice)

		self.assertEqual(invoice["payments"], [
			{"mode_of_payment": "Debit Card", "amount": 40, "dgii_encf_payment_method": "Tarjeta de débito"}
		])
		self.assertEqual(invoice["outstanding_amount"], 60)
		self.assertEqual(sum(row["amount"] for row in invoice["payments"]), invoice["paid_amount"])

	def test_b02_and_ecf_payments_without_mapping_are_rejected(self):
		for invoice in (
			{"ncf_type": "B02", "payments": [{"mode_of_payment": "Unmapped", "amount": 20}]},
			{"dgii_ecf_type": "44", "payments": [{"mode_of_payment": "Unmapped", "amount": 20}]},
		):
			with self.subTest(invoice_type=invoice.get("ncf_type") or invoice.get("dgii_ecf_type")):
				with self.assertRaisesRegex(ValueError, "DGII payment method"):
					dgii_payments.apply_sales_invoice_payment_classifications(invoice)

	def test_no_payment_rows_do_not_create_a_default_tender(self):
		invoice = {"is_pos": 1, "dgii_ecf_type": "32", "payments": []}

		dgii_payments.apply_sales_invoice_payment_classifications(invoice)

		self.assertEqual(invoice["payments"], [])
		self.fake_frappe.db.get_value.assert_not_called()

	def test_before_submit_supplies_base_outstanding_amount_for_ecf(self):
		invoice = SimpleNamespace(
			dgii_ecf_type="32",
			outstanding_amount=60,
			conversion_rate=2,
			payments=[],
		)

		dgii_payments.before_submit_sales_invoice(invoice)

		self.assertEqual(invoice.base_outstanding_amount, 120)

	def test_before_submit_reconciles_stale_partial_payment_balance(self):
		invoice = SimpleNamespace(
			is_pos=1,
			dgii_ecf_type="32",
			grand_total=3550.8,
			paid_amount=3009.15,
			outstanding_amount=541.85,
			payments=[{"mode_of_payment": "Cash", "amount": 3009.15}],
			taxes=[],
			write_off_amount=0,
			advance_paid=0,
			conversion_rate=1,
			precision=lambda _fieldname: 2,
		)

		dgii_payments.before_submit_sales_invoice(invoice)

		self.assertEqual(invoice.outstanding_amount, 541.65)
		self.assertEqual(invoice.base_outstanding_amount, 541.65)

	def test_before_submit_clears_rounded_balance_when_exact_total_is_paid(self):
		invoice = SimpleNamespace(
			is_pos=1,
			dgii_ecf_type="32",
			grand_total=203.74,
			rounded_total=204,
			rounding_adjustment=0.26,
			paid_amount=203.74,
			outstanding_amount=0.26,
			payments=[{"mode_of_payment": "Cash", "amount": 203.74}],
			taxes=[],
			write_off_amount=0,
			advance_paid=0,
			conversion_rate=1,
			precision=lambda _fieldname: 2,
		)

		dgii_payments.before_submit_sales_invoice(invoice)

		self.assertEqual(invoice.outstanding_amount, 0)

	def test_after_submit_persists_balance_reconciled_after_erpnext_posting(self):
		invoice = SimpleNamespace(
			is_pos=1,
			dgii_ecf_type="32",
			status="Partly Paid",
			grand_total=100,
			paid_amount=100,
			outstanding_amount=0.05,
			payments=[{"mode_of_payment": "Cash", "amount": 100}],
			taxes=[],
			write_off_amount=0,
			advance_paid=0,
			conversion_rate=1,
			precision=lambda _fieldname: 2,
			db_set=Mock(),
			set_status=Mock(),
		)

		dgii_payments.reconcile_pos_ecf_outstanding_after_submit(invoice)

		self.assertEqual(invoice.outstanding_amount, 0)
		self.assertEqual(invoice.base_outstanding_amount, 0)
		invoice.db_set.assert_called_once_with("outstanding_amount", 0, update_modified=False)
		invoice.set_status.assert_called_once_with(update=True, update_modified=False)

	def test_after_submit_persists_balance_already_reconciled_in_memory(self):
		invoice = SimpleNamespace(
			is_pos=1,
			dgii_ecf_type="32",
			status="Partly Paid",
			grand_total=3247.95,
			rounded_total=3248,
			rounding_adjustment=0.05,
			paid_amount=3247.95,
			outstanding_amount=0,
			payments=[{"mode_of_payment": "Cash", "amount": 3247.95}],
			taxes=[],
			write_off_amount=0,
			advance_paid=0,
			conversion_rate=1,
			precision=lambda _fieldname: 2,
			db_set=Mock(),
			set_status=Mock(),
		)

		dgii_payments.reconcile_pos_ecf_outstanding_after_submit(invoice)

		invoice.db_set.assert_called_once_with("outstanding_amount", 0, update_modified=False)
		invoice.set_status.assert_called_once_with(update=True, update_modified=False)

	def test_before_submit_does_not_reconcile_when_write_off_is_used(self):
		invoice = SimpleNamespace(
			is_pos=1,
			dgii_ecf_type="32",
			grand_total=100,
			paid_amount=40,
			outstanding_amount=59,
			payments=[{"mode_of_payment": "Cash", "amount": 40}],
			taxes=[],
			write_off_amount=1,
			advance_paid=0,
			conversion_rate=1,
			precision=lambda _fieldname: 2,
		)

		dgii_payments.before_submit_sales_invoice(invoice)

		self.assertEqual(invoice.outstanding_amount, 59)

	def test_before_submit_does_not_replace_native_base_outstanding_amount(self):
		invoice = SimpleNamespace(
			dgii_ecf_type="32",
			outstanding_amount=60,
			conversion_rate=2,
			base_outstanding_amount=115,
			payments=[],
		)
		self.fake_frappe.get_meta.side_effect = lambda doctype: SimpleNamespace(
			has_field=lambda fieldname: (
				doctype == "Sales Invoice" and fieldname == "base_outstanding_amount"
			)
		)

		dgii_payments.before_submit_sales_invoice(invoice)

		self.assertEqual(invoice.base_outstanding_amount, 115)

	def test_payment_entry_uses_mode_mapping_without_custom_payment_entry_field(self):
		self.fake_frappe.get_meta.side_effect = lambda doctype: SimpleNamespace(
			has_field=lambda fieldname: (
				doctype == "Mode of Payment" and fieldname == dgii_payments.MODE_OF_PAYMENT_FIELD
			)
		)
		payment_entry = SimpleNamespace(
			mode_of_payment="Card",
			dgii_payment_method="legacy snapshot",
			references=[
				{
					"reference_doctype": "Sales Invoice",
					"reference_name": "SINV-TEST-2",
					"allocated_amount": 40,
				}
			],
			paid_amount=40,
		)
		invoice = {"dgii_ecf_type": "31", "name": "SINV-TEST-2"}

		result = dgii_payments.apply_payment_entry_classification(payment_entry, invoice)

		self.assertEqual(result, "Tarjeta de crédito")
		self.assertEqual(payment_entry.dgii_payment_method, "legacy snapshot")
		self.assertEqual(payment_entry.paid_amount, 40)
		self.assertEqual(payment_entry.references[0]["reference_name"], "SINV-TEST-2")
		self.assertEqual(payment_entry.references[0]["allocated_amount"], 40)
		self.assertNotIn("Payment Entry", [call.args[0] for call in self.fake_frappe.get_meta.call_args_list])

	def test_payment_entry_rejects_missing_mode_mapping_for_fiscal_invoice(self):
		self.fake_frappe.db.get_value.return_value = None
		payment_entry = SimpleNamespace(mode_of_payment="Unmapped", paid_amount=40)
		invoice = {"dgii_ecf_type": "31", "name": "SINV-TEST-3"}

		with self.assertRaisesRegex(ValueError, "DGII payment method"):
			dgii_payments.apply_payment_entry_classification(payment_entry, invoice)

		self.assertFalse(hasattr(payment_entry, "dgii_payment_method"))

	def test_payment_entry_without_fiscal_app_does_not_require_custom_fields(self):
		self.fake_frappe.get_installed_apps.return_value = ["frappe", "erpnext", "pos_next"]
		payment_entry = SimpleNamespace(mode_of_payment="Unmapped", paid_amount=40)
		invoice = {"dgii_ecf_type": "31", "name": "SINV-TEST-4"}

		result = dgii_payments.apply_payment_entry_classification(payment_entry, invoice)

		self.assertIsNone(result)
		self.fake_frappe.db.get_value.assert_not_called()
		self.assertFalse(hasattr(payment_entry, "dgii_payment_method"))

	def test_unpaid_non_electronic_invoice_does_not_require_dgii_configuration(self):
		self.fake_frappe.get_installed_apps.return_value = ["frappe", "erpnext", "pos_next"]
		invoice = {"is_pos": 1, "payments": [{"mode_of_payment": "Cash", "amount": 10}]}
		self.fake_frappe.db.get_value.side_effect = None
		self.fake_frappe.db.get_value.return_value = None

		dgii_payments.apply_sales_invoice_payment_classifications(invoice)

		self.assertIsNone(invoice["payments"][0].get("dgii_encf_payment_method"))

	def test_paused_ecf_invoice_without_fiscal_type_keeps_standard_payment_flow(self):
		invoice = {
			"is_pos": 1,
			"dgii_ecf_type": "",
			"payments": [{"mode_of_payment": "Unmapped", "amount": 10}],
		}
		self.fake_frappe.db.get_value.return_value = None

		dgii_payments.apply_sales_invoice_payment_classifications(invoice)

		self.assertIsNone(invoice["payments"][0].get("dgii_encf_payment_method"))

	def test_pos_install_does_not_create_duplicate_dgii_payment_fields(self):
		install_source = (Path(__file__).resolve().parents[1] / "install.py").read_text(
			encoding="utf-8"
		)

		self.assertNotIn("ensure_dgii_payment_classification_fields", install_source)
		self.assertNotIn("posnext_dgii_payment_method", install_source)

	def test_initial_pos_checkout_does_not_create_payment_entries(self):
		app_root = Path(__file__).resolve().parents[2]
		source = (app_root / "pos_next" / "api" / "invoices.py").read_text(encoding="utf-8")
		tree = ast.parse(source)
		submit_invoice = next(
			node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "submit_invoice"
		)
		called_functions = {
			node.func.id for node in ast.walk(submit_invoice) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
		}
		called_attributes = {
			node.func.attr
			for node in ast.walk(submit_invoice)
			if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
		}
		self.assertIn("submit", called_attributes)
		self.assertNotIn("create_payment_entry", called_functions)

	def test_api_and_sales_invoice_hooks_import_in_a_clean_process(self):
		app_root = Path(__file__).resolve().parents[2]
		env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(app_root), *sys.path])}
		result = subprocess.run(
			[
				sys.executable,
				"-c",
				"from pos_next.api import dgii_payments, invoices, partial_payments; "
				"import pos_next.hooks as hooks; "
				"assert callable(dgii_payments.apply_sales_invoice_payment_classifications); "
				"assert callable(partial_payments.create_payment_entry); "
				"assert hooks.doc_events['Sales Invoice']['before_submit']",
			],
			cwd=app_root,
			env=env,
			capture_output=True,
			text=True,
		)
		self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
	unittest.main()