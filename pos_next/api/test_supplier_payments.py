import importlib
import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import frappe

from pos_next.api import dgii_payments
from pos_next.api import supplier_payments
from pos_next.pos_next.doctype.pos_closing_shift import pos_closing_shift
from pos_next.pos_next.doctype.pos_closing_shift.pos_closing_shift import _aggregate_payment


class TestPOSSupplierPaymentHelpers(unittest.TestCase):
	@patch("pos_next.api.expenses._", side_effect=lambda message: message)
	@patch("pos_next.api.supplier_payments.frappe.get_doc")
	@patch("pos_next.api.expenses.frappe.throw", side_effect=RuntimeError("administrators only"))
	@patch("pos_next.api.expenses.frappe.get_roles", return_value=[])
	@patch("pos_next.api.expenses.frappe.session")
	def test_cashier_cannot_cancel_supplier_payment(
		self, mock_session, _roles, _throw, mock_get_doc, _translate
	):
		mock_session.user = "cashier@example.com"
		with self.assertRaisesRegex(RuntimeError, "administrators only"):
			supplier_payments.cancel_supplier_payment("ACC-PAY-001", "POSNEXT", "POS-OPEN-1")
		mock_get_doc.assert_not_called()

	def test_edit_supplier_payment_cancels_original_and_posts_audited_replacement(self):
		previous_db = getattr(frappe.local, "db", None)
		frappe.local.db = SimpleNamespace(get_value=Mock())

		def restore_db():
			if previous_db is None:
				try:
					del frappe.local.db
				except AttributeError:
					pass
			else:
				frappe.local.db = previous_db

		self.addCleanup(restore_db)
		original = SimpleNamespace(
			docstatus=1,
			posa_is_pos_supplier_payment=1,
			posa_pos_opening_shift="POS-OPEN-1",
			posa_pos_profile="POSNEXT",
			company="Company",
			payment_type="Pay",
			party_type="Supplier",
			posa_supplier_invoice="ACC-PINV-001",
		)
		original.get = lambda field, default=None: getattr(original, field, default)
		shift = SimpleNamespace(company="Company")
		with (
			patch("pos_next.api.supplier_payments._require_payment_admin"),
			patch(
				"pos_next.api.supplier_payments._validate_pos_supplier_payment_context",
				return_value=shift,
			),
			patch("pos_next.api.supplier_payments._require_supplier_payment_fields"),
			patch("pos_next.api.supplier_payments.frappe.get_doc", return_value=original),
			patch("pos_next.api.supplier_payments.cancel_supplier_payment") as cancel,
			patch(
				"pos_next.api.supplier_payments.create_supplier_payment",
				return_value={"payment_entry": "ACC-PAY-002"},
			) as create,
			patch("pos_next.api.supplier_payments.frappe.generate_hash", return_value="hash"),
			patch("pos_next.api.supplier_payments._", side_effect=lambda message: message),
		):
			result = supplier_payments.edit_supplier_payment(
				payment_entry="ACC-PAY-001",
				pos_profile="POSNEXT",
				pos_opening_shift="POS-OPEN-1",
				amount=125,
				mode_of_payment="Cash",
				remarks="Corrected amount",
			)

		cancel.assert_called_once_with("ACC-PAY-001", "POSNEXT", "POS-OPEN-1")
		create.assert_called_once_with(
			pos_profile="POSNEXT",
			pos_opening_shift="POS-OPEN-1",
			purchase_invoice="ACC-PINV-001",
			amount=125,
			mode_of_payment="Cash",
			request_id="edit-ACC-PAY-001-hash",
			remarks="[POS Next correction replacing ACC-PAY-001] Corrected amount",
			admin_operation=1,
		)
		self.assertEqual(result["cancelled_payment_entry"], "ACC-PAY-001")

	def test_api_module_imports_without_loading_or_emitting_an_invoice(self):
		module = importlib.reload(supplier_payments)
		self.assertTrue(callable(module.create_supplier_payment))
		self.assertTrue(callable(module.get_pos_supplier_payments))

	def test_payment_remark_contains_stable_pos_next_audit_reference(self):
		remark = supplier_payments._supplier_payment_remark(
			"PINV-TEST-1", "POSNEXT", "POS-OPEN-1", "Urgent supplier payment"
		)

		self.assertIn("POS NEXT SUPPLIER PAYMENT", remark)
		self.assertIn("Purchase Invoice: PINV-TEST-1", remark)
		self.assertIn("POS Profile: POSNEXT", remark)
		self.assertIn("POS Opening Shift: POS-OPEN-1", remark)
		self.assertTrue(remark.endswith("Urgent supplier payment"))

	def test_payment_must_be_positive_and_not_exceed_outstanding(self):
		self.assertEqual(supplier_payments._validate_supplier_payment_amount("40.00", 100), 40)
		with self.assertRaises(frappe.ValidationError):
			supplier_payments._validate_supplier_payment_amount(0, 100)
		with self.assertRaises(frappe.ValidationError):
			supplier_payments._validate_supplier_payment_amount(101, 100)

	def test_supplier_payments_setting_is_checked_per_pos_profile(self):
		with patch.object(
			supplier_payments.frappe.db,
			"get_value",
			side_effect=["POS-SETTINGS-1", 0],
		) as get_value, patch.object(
			supplier_payments.frappe.db, "has_column", return_value=True
		):
			with self.assertRaises(frappe.ValidationError):
				supplier_payments._validate_supplier_payments_enabled("POSNEXT")

		self.assertEqual(get_value.call_count, 2)

	def test_partial_payment_allocates_to_purchase_invoice_and_preserves_balance(self):
		invoice = frappe._dict(
			{
				"name": "PINV-TEST-1",
				"base_rounded_total": 100,
				"base_grand_total": 100,
				"outstanding_amount": 70,
			}
		)
		payment_entry = frappe._dict(
			{
				"references": [
					frappe._dict(
						{
							"reference_doctype": "Purchase Invoice",
							"reference_name": "PINV-TEST-1",
							"payment_term": "Term 1",
							"payment_term_outstanding": 20,
							"allocated_amount": 0,
						}
					),
					frappe._dict(
						{
							"reference_doctype": "Purchase Invoice",
							"reference_name": "PINV-TEST-1",
							"payment_term": "Term 2",
							"payment_term_outstanding": 50,
							"allocated_amount": 0,
						}
					),
				]
			}
		)

		supplier_payments._set_supplier_payment_references(payment_entry, invoice, 40, 2)

		self.assertEqual([row.allocated_amount for row in payment_entry.references], [20, 20])
		self.assertEqual([row.total_amount for row in payment_entry.references], [100, 100])
		self.assertEqual([row.outstanding_amount for row in payment_entry.references], [70, 70])

	def test_payment_references_cannot_be_allocated_to_another_document(self):
		invoice = frappe._dict(
			{
				"name": "PINV-TEST-1",
				"base_rounded_total": 100,
				"base_grand_total": 100,
				"outstanding_amount": 100,
			}
		)
		payment_entry = frappe._dict(
			{
				"references": [
					frappe._dict(
						{
							"reference_doctype": "Purchase Invoice",
							"reference_name": "PINV-OTHER",
							"allocated_amount": 100,
						}
					)
				]
			}
		)

		with self.assertRaises(frappe.ValidationError):
			supplier_payments._set_supplier_payment_references(payment_entry, invoice, 50, 2)

	def test_retried_request_returns_existing_submitted_payment_only_for_same_payload(self):
		existing = frappe._dict(
			{
				"name": "ACC-PAY-TEST-1",
				"docstatus": 1,
				"posa_pos_opening_shift": "POS-OPEN-1",
				"posa_pos_profile": "POSNEXT",
				"posa_supplier_invoice": "PINV-TEST-1",
				"paid_amount": 25,
				"mode_of_payment": "Cash",
			}
		)

		result = supplier_payments._return_existing_payment(
			existing,
			purchase_invoice="PINV-TEST-1",
			pos_opening_shift="POS-OPEN-1",
			pos_profile="POSNEXT",
			amount=25,
			mode_of_payment="Cash",
		)
		self.assertTrue(result["already_posted"])
		self.assertEqual(result["payment_entry"], "ACC-PAY-TEST-1")

		with self.assertRaises(frappe.ValidationError):
			supplier_payments._return_existing_payment(
				existing,
				purchase_invoice="PINV-OTHER",
				pos_opening_shift="POS-OPEN-1",
				pos_profile="POSNEXT",
				amount=25,
				mode_of_payment="Cash",
			)

	def test_supplier_payment_posts_standard_payment_entry_against_invoice(self):
		shift = frappe._dict(
			{"name": "POS-OPEN-1", "company": "Example Co", "period_start_date": "2026-12-04"}
		)
		invoice = frappe._dict(
			{
				"name": "PINV-TEST-1",
				"docstatus": 1,
				"is_return": 0,
				"company": "Example Co",
				"currency": "DOP",
				"outstanding_amount": 100,
				"dgii_ecf_type": "31",
				"base_rounded_total": 150,
				"base_grand_total": 150,
				"check_permission": Mock(),
			}
		)
		payment_reference = frappe._dict(
			{
				"reference_doctype": "Purchase Invoice",
				"reference_name": "PINV-TEST-1",
				"allocated_amount": 0,
			}
		)
		payment_entry = frappe._dict(
			{
				"name": "ACC-PAY-TEST-2",
				"paid_amount": 40,
				"paid_from_account_currency": "DOP",
				"paid_to_account_currency": "DOP",
				"received_amount": 40,
				"dgii_payment_method": None,
				"references": [payment_reference],
				"insert": Mock(),
				"submit": Mock(),
			}
		)
		payment_entry.insert.side_effect = lambda: self.assertEqual(
			payment_entry.dgii_payment_method, "Efectivo"
		)

		with (
			patch.object(supplier_payments, "_validate_pos_supplier_payment_context", return_value=shift),
			patch.object(supplier_payments, "_require_supplier_payment_fields"),
			patch.object(supplier_payments, "_get_idempotent_payment", return_value=None),
			patch.object(supplier_payments, "validate_open_shift", return_value=shift),
			patch.object(supplier_payments, "validate_mode_of_payment", return_value="Cash - Example Co"),
			patch.object(supplier_payments, "_validate_cash_account_currency"),
			patch.object(supplier_payments, "_shift_posting_date", return_value="2026-12-04"),
			patch.object(supplier_payments.frappe.db, "get_value", return_value="POS-OPEN-1"),
			patch.object(supplier_payments.frappe, "has_permission", return_value=True),
			patch.object(supplier_payments.frappe, "get_doc", return_value=invoice),
			patch.object(supplier_payments.frappe, "get_cached_value", return_value="DOP"),
			patch.object(supplier_payments.frappe, "get_precision", return_value=2),
			patch.object(dgii_payments, "_requires_dgii_payment_method", return_value=True),
			patch.object(dgii_payments, "_has_field", return_value=True),
			patch.object(dgii_payments, "get_mode_of_payment_dgii_method", return_value="Efectivo"),
			patch(
				"erpnext.accounts.doctype.payment_entry.payment_entry.get_payment_entry",
				return_value=payment_entry,
			) as get_payment_entry,
		):
			result = supplier_payments.create_supplier_payment(
				pos_profile="POSNEXT",
				pos_opening_shift="POS-OPEN-1",
				purchase_invoice="PINV-TEST-1",
				amount=40,
				mode_of_payment="Cash",
				request_id="request-test-2",
			)

		get_payment_entry.assert_called_once_with(
			"Purchase Invoice",
			"PINV-TEST-1",
			party_amount=40,
			bank_account="Cash - Example Co",
			payment_type="Pay",
			reference_date="2026-12-04",
		)
		self.assertEqual(payment_reference.allocated_amount, 40)
		self.assertEqual(payment_entry.posa_is_pos_supplier_payment, 1)
		self.assertEqual(payment_entry.posa_supplier_invoice, "PINV-TEST-1")
		self.assertEqual(payment_entry.posa_pos_profile, "POSNEXT")
		self.assertEqual(payment_entry.posa_pos_opening_shift, "POS-OPEN-1")
		self.assertIn("POS NEXT SUPPLIER PAYMENT", payment_entry.remarks)
		self.assertIn("Purchase Invoice: PINV-TEST-1", payment_entry.remarks)
		self.assertEqual(result["payment_entry"], "ACC-PAY-TEST-2")
		payment_entry.insert.assert_called_once_with()
		payment_entry.submit.assert_called_once_with()

class TestSupplierPaymentShiftListing(unittest.TestCase):
	def test_supplier_disbursement_reduces_the_expected_cash_for_its_method(self):
		payments = [
			frappe._dict(
				{
					"mode_of_payment": "Cash",
					"opening_amount": 200,
					"expected_amount": 450,
				}
			)
		]

		_aggregate_payment(payments, "Cash", -75)

		self.assertEqual(payments[0].opening_amount, 200)
		self.assertEqual(payments[0].expected_amount, 375)

	def test_only_submitted_pos_supplier_payments_for_the_shift_are_loaded(self):
		entry = frappe._dict(
			{
				"name": "ACC-PAY-TEST-3",
				"posting_date": "2026-12-04",
				"creation": "2026-12-04 10:30:00",
				"party": "SUP-1",
				"paid_amount": 30,
				"mode_of_payment": "Cash",
				"posa_supplier_invoice": "PINV-TEST-3",
				"remarks": "Test payment",
				"owner": "cashier@example.com",
			}
		)
		with (
			patch.object(supplier_payments.frappe.db, "has_column", return_value=True),
			patch.object(supplier_payments.frappe, "get_all", return_value=[entry]) as get_all,
		):
			payments = supplier_payments.get_pos_supplier_payments("POS-OPEN-3")

		filters = get_all.call_args.kwargs["filters"]
		fields = get_all.call_args.kwargs["fields"]
		self.assertEqual(filters["docstatus"], 1)
		self.assertEqual(filters["posa_pos_opening_shift"], "POS-OPEN-3")
		self.assertIn("remarks", fields)
		self.assertIn("posting_date", fields)
		self.assertIn("creation", fields)
		self.assertNotIn("user_remark", fields)
		self.assertEqual(len(payments), 1)
		self.assertEqual(payments[0].amount, 30)
		self.assertEqual(payments[0].posting_date, "2026-12-04")
		self.assertEqual(payments[0].creation, "2026-12-04 10:30:00")
		self.assertEqual(payments[0].purchase_invoice, "PINV-TEST-3")
		self.assertEqual(payments[0].remarks, "Test payment")

	def test_shift_payment_listing_returns_count_total_and_company_currency(self):
		shift = frappe._dict({"company": "Example Co"})
		payments = [frappe._dict({"amount": 30}), frappe._dict({"amount": 12.5})]
		with (
			patch.object(supplier_payments, "_validate_pos_supplier_payment_context", return_value=shift),
			patch.object(supplier_payments, "get_pos_supplier_payments", return_value=payments),
			patch.object(supplier_payments.frappe, "get_precision", return_value=2),
			patch.object(supplier_payments.frappe, "get_cached_value", return_value="DOP"),
		):
			result = supplier_payments.get_supplier_payments_for_shift("POSNEXT", "POS-OPEN-3")

		self.assertEqual(result["payments"], payments)
		self.assertEqual(result["count"], 2)
		self.assertEqual(result["total"], 42.5)
		self.assertEqual(result["company_currency"], "DOP")

	def test_closing_submit_rebuilds_expected_amount_and_preserves_cashier_count(self):
		opening_shift = SimpleNamespace(
			as_dict=Mock(return_value={"name": "POS-OPEN-4", "company": "Example Co"})
		)
		server_row = frappe._dict(
			{
				"mode_of_payment": "Cash",
				"expected_amount": 300,
				"closing_amount": 0,
				"_touched": False,
			}
		)
		server_data = {"payment_reconciliation": [server_row]}
		closing_doc = SimpleNamespace(flags=SimpleNamespace(), name="POS-CLOSE-4", save=Mock(), submit=Mock())
		get_doc = Mock(side_effect=[opening_shift, closing_doc])
		client_payload = {
			"pos_opening_shift": "POS-OPEN-4",
			"expected_amount": 999999,
			"total_pos_supplier_payments": 0,
			"payment_reconciliation": [
				{
					"mode_of_payment": "Cash",
					"expected_amount": 999999,
					"closing_amount": 250,
					"_touched": True,
				}
			],
		}

		with (
			patch.object(pos_closing_shift.frappe, "get_doc", get_doc),
			patch.object(
				pos_closing_shift,
				"_make_closing_shift_from_opening",
				return_value=server_data,
			) as recalculate,
			patch.object(pos_closing_shift, "_get_unconfirmed_payment_modes", return_value=[]),
		):
			result = pos_closing_shift.submit_closing_shift(json.dumps(client_payload))

		recalculate.assert_called_once_with(
			json.dumps({"name": "POS-OPEN-4", "company": "Example Co"}), submit_printed=False
		)
		persisted_data = get_doc.call_args_list[1].args[0]
		self.assertEqual(persisted_data["payment_reconciliation"][0]["expected_amount"], 300)
		self.assertEqual(persisted_data["payment_reconciliation"][0]["closing_amount"], 250)
		self.assertNotIn("expected_amount", persisted_data)
		self.assertEqual(result, "POS-CLOSE-4")
		closing_doc.save.assert_called_once_with()
		closing_doc.submit.assert_called_once_with()