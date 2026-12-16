import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import frappe

from pos_next.api import credit_notes
from pos_next.authorization import gate, registry


def make_fake_frappe():
	def throw(message, exception=None):
		raise (exception or ValueError)(message)

	return SimpleNamespace(db=Mock(), get_cached_doc=Mock(), throw=throw)


class TestEcfCreditNotes(unittest.TestCase):
	def setUp(self):
		self.pos_ecf_setting = patch.object(credit_notes, "is_pos_ecf_enabled", return_value=True)
		self.pos_ecf_setting.start()
		self.addCleanup(self.pos_ecf_setting.stop)

	def test_return_against_e_cf_invoice_is_marked_as_type_34(self):
		return_invoice = frappe._dict(
			doctype="Sales Invoice", is_return=1, return_against="INV-001"
		)
		original_invoice = frappe._dict(name="INV-001", docstatus=1, dgii_ecf_type="31")
		original_ecf = frappe._dict(ecf_type="31")
		fake_frappe = make_fake_frappe()
		fake_frappe.get_cached_doc.return_value = original_invoice

		with (
			patch.object(credit_notes, "frappe", fake_frappe),
			patch.object(credit_notes, "_ecf_app_available", return_value=True),
			patch.object(credit_notes, "_get_invoice_ecf_document", return_value=original_ecf),
		):
			credit_notes.prepare_sales_invoice_credit_note(return_invoice)

		self.assertEqual(return_invoice.dgii_ecf_type, "34")

	def test_prepare_credit_note_sets_required_metadata_and_normalizes_empty_reference_quantity(self):
		return_invoice = frappe._dict(
			doctype="Sales Invoice",
			is_return=1,
			return_against="INV-001",
			grand_total=-20,
			remarks="Productos devueltos",
			items=[
				frappe._dict(dgii_reference_quantity=0, dgii_reference_unit=None),
				frappe._dict(dgii_reference_quantity=2, dgii_reference_unit=None),
			],
		)
		original_invoice = frappe._dict(name="INV-001", docstatus=1, dgii_ecf_type="31")
		original_ecf = frappe._dict(ecf_type="31", grand_total=100)
		fake_frappe = make_fake_frappe()
		fake_frappe.get_cached_doc.return_value = original_invoice

		with (
			patch.object(credit_notes, "frappe", fake_frappe),
			patch.object(credit_notes, "_ecf_app_available", return_value=True),
			patch.object(credit_notes, "_get_invoice_ecf_document", return_value=original_ecf),
		):
			credit_notes.prepare_sales_invoice_credit_note(return_invoice)

		self.assertEqual(return_invoice.dgii_ecf_type, "34")
		self.assertEqual(return_invoice.dgii_modification_code, credit_notes.MODIFICATION_CODE_AMOUNT)
		self.assertEqual(return_invoice.dgii_modification_reason, "Productos devueltos")
		self.assertIsNone(return_invoice.get("items")[0].dgii_reference_quantity)
		self.assertEqual(return_invoice.get("items")[1].dgii_reference_quantity, 2)

	def test_full_return_uses_full_annulment_modification_code(self):
		return_invoice = frappe._dict(
			doctype="Sales Invoice", is_return=1, return_against="INV-001", grand_total=-100
		)
		original_invoice = frappe._dict(name="INV-001", docstatus=1, dgii_ecf_type="31")
		original_ecf = frappe._dict(ecf_type="31", grand_total=100)
		fake_frappe = make_fake_frappe()
		fake_frappe.get_cached_doc.return_value = original_invoice

		with (
			patch.object(credit_notes, "frappe", fake_frappe),
			patch.object(credit_notes, "_ecf_app_available", return_value=True),
			patch.object(credit_notes, "_get_invoice_ecf_document", return_value=original_ecf),
		):
			credit_notes.prepare_sales_invoice_credit_note(return_invoice)

		self.assertEqual(return_invoice.dgii_modification_code, credit_notes.MODIFICATION_CODE_FULL_ANNULMENT)
		self.assertEqual(return_invoice.dgii_modification_reason, credit_notes.DEFAULT_MODIFICATION_REASON)

	def test_regular_return_without_e_cf_is_not_changed(self):
		return_invoice = frappe._dict(
			doctype="Sales Invoice", is_return=1, return_against="INV-001"
		)
		original_invoice = frappe._dict(name="INV-001", docstatus=1, dgii_ecf_type=None)
		fake_frappe = make_fake_frappe()
		fake_frappe.get_cached_doc.return_value = original_invoice

		with (
			patch.object(credit_notes, "frappe", fake_frappe),
			patch.object(credit_notes, "_ecf_app_available", return_value=True),
			patch.object(credit_notes, "_get_invoice_ecf_document", return_value=None),
		):
			credit_notes.prepare_sales_invoice_credit_note(return_invoice)

		self.assertIsNone(return_invoice.get("dgii_ecf_type"))

	def test_return_with_source_type_but_missing_dgii_app_fails_closed(self):
		return_invoice = frappe._dict(
			doctype="Sales Invoice", is_return=1, return_against="INV-001"
		)
		original_invoice = frappe._dict(name="INV-001", docstatus=1, dgii_ecf_type="31")
		fake_frappe = make_fake_frappe()
		fake_frappe.get_cached_doc.return_value = original_invoice

		with (
			patch.object(credit_notes, "frappe", fake_frappe),
			patch.object(credit_notes, "_", side_effect=lambda message: message),
			patch.object(credit_notes, "_ecf_app_available", return_value=False),
		):
			with self.assertRaisesRegex(ValueError, "Install and migrate dgii_encf"):
				credit_notes.prepare_sales_invoice_credit_note(return_invoice)

	def test_credit_note_requires_accepted_original_and_available_sequence(self):
		return_invoice = frappe._dict(
			doctype="Sales Invoice",
			is_return=1,
			return_against="INV-001",
			dgii_ecf_type="34",
			company="Company A",
			customer="Customer A",
		)
		original_invoice = frappe._dict(
			name="INV-001",
			docstatus=1,
			company="Company A",
			customer="Customer A",
			tax_id="101010101",
		)
		original_ecf = frappe._dict(ecf_type="31", dgii_status="Aceptado")
		fake_frappe = make_fake_frappe()
		fake_frappe.get_cached_doc.return_value = original_invoice
		fake_frappe.db.exists.return_value = True

		with (
			patch.object(credit_notes, "frappe", fake_frappe),
			patch.object(credit_notes, "_ecf_app_available", return_value=True),
			patch.object(credit_notes, "_get_invoice_ecf_document", return_value=original_ecf),
			patch.object(credit_notes, "_available_sequences", return_value={"34"}),
		):
			credit_notes.validate_sales_invoice_credit_note(return_invoice)

		original_ecf.dgii_status = "No enviado"
		with (
			patch.object(credit_notes, "frappe", fake_frappe),
			patch.object(credit_notes, "_", side_effect=lambda message: message),
			patch.object(credit_notes, "_ecf_app_available", return_value=True),
			patch.object(credit_notes, "_get_invoice_ecf_document", return_value=original_ecf),
		):
			with self.assertRaises(ValueError):
				credit_notes.validate_sales_invoice_credit_note(return_invoice)

	def test_low_value_type_32_credit_note_does_not_require_buyer_identity(self):
		for ecf_type, original_total, currency, base_total, expected_error in (
			("32", "249999.99", "DOP", None, False),
			("32", "250000.00", "DOP", None, True),
			("32", "4000.00", "USD", "249999.99", False),
			("32", "4000.00", "USD", "250000.00", True),
			("31", "100.00", "DOP", None, True),
		):
			with self.subTest(ecf_type=ecf_type, original_total=original_total, currency=currency):
				return_invoice = frappe._dict(
					doctype="Sales Invoice",
					is_return=1,
					return_against="INV-001",
					dgii_ecf_type="34",
					company="Company A",
					customer="Customer A",
				)
				original_invoice = frappe._dict(
					name="INV-001",
					docstatus=1,
					company="Company A",
					customer="Customer A",
					tax_id="",
					customer_name="",
					base_grand_total=base_total,
				)
				original_ecf = frappe._dict(
					ecf_type=ecf_type,
					dgii_status="Aceptado",
					grand_total=original_total,
					currency=currency,
					buyer_rnc="",
					buyer_name="",
				)
				fake_frappe = make_fake_frappe()
				fake_frappe.get_cached_doc.return_value = original_invoice
				fake_frappe.db.exists.return_value = True
				fake_frappe.db.get_value.return_value = ""

				with (
					patch.object(credit_notes, "frappe", fake_frappe),
					patch.object(credit_notes, "_ecf_app_available", return_value=True),
					patch.object(credit_notes, "_get_invoice_ecf_document", return_value=original_ecf),
					patch.object(credit_notes, "_available_sequences", return_value={"34"}),
				):
					if expected_error:
						with self.assertRaisesRegex(ValueError, "RNC/Cédula or foreign identifier"):
							credit_notes.validate_sales_invoice_credit_note(return_invoice)
					else:
						credit_notes.validate_sales_invoice_credit_note(return_invoice)

	def test_high_value_type_32_credit_note_accepts_the_original_foreign_buyer_id(self):
		return_invoice = frappe._dict(
			doctype="Sales Invoice",
			is_return=1,
			return_against="INV-001",
			dgii_ecf_type="34",
			company="Company A",
			customer="Customer A",
		)
		original_invoice = frappe._dict(
			name="INV-001",
			docstatus=1,
			company="Company A",
			customer="Customer A",
			currency="DOP",
			customer_name="Comprador extranjero",
		)
		original_ecf = frappe._dict(
			ecf_type="32",
			dgii_status="Aceptado",
			grand_total=250000,
			currency="DOP",
			buyer_rnc="",
			buyer_foreign_id="PASSPORT-123",
			buyer_name="Comprador extranjero",
		)
		fake_frappe = make_fake_frappe()
		fake_frappe.get_cached_doc.return_value = original_invoice
		fake_frappe.db.exists.return_value = True

		with (
			patch.object(credit_notes, "frappe", fake_frappe),
			patch.object(credit_notes, "_ecf_app_available", return_value=True),
			patch.object(credit_notes, "_get_invoice_ecf_document", return_value=original_ecf),
			patch.object(credit_notes, "_available_sequences", return_value={"34"}),
		):
			credit_notes.validate_sales_invoice_credit_note(return_invoice)

	def test_before_submit_recovers_missing_type_for_return_linked_to_ecf(self):
		return_invoice = frappe._dict(
			doctype="Sales Invoice",
			is_return=1,
			return_against="INV-001",
			company="Company A",
			customer="Customer A",
		)
		original_invoice = frappe._dict(
			name="INV-001",
			docstatus=1,
			company="Company A",
			customer="Customer A",
			tax_id="101010101",
		)
		original_ecf = frappe._dict(ecf_type="31", dgii_status="Aceptado")
		fake_frappe = make_fake_frappe()
		fake_frappe.get_cached_doc.return_value = original_invoice
		fake_frappe.db.exists.return_value = True

		with (
			patch.object(credit_notes, "frappe", fake_frappe),
			patch.object(credit_notes, "_ecf_app_available", return_value=True),
			patch.object(credit_notes, "_get_invoice_ecf_document", return_value=original_ecf),
			patch.object(credit_notes, "_available_sequences", return_value={"34"}),
		):
			credit_notes.validate_sales_invoice_credit_note(return_invoice)

		self.assertEqual(return_invoice.dgii_ecf_type, "34")

	def test_ecf_document_references_original_number_date_total_and_reason(self):
		return_invoice = frappe._dict(
			name="RET-001",
			is_return=1,
			return_against="INV-001",
			remarks="Productos devueltos por el cliente",
			grand_total=-680,
		)
		document = frappe._dict(
			ecf_type="34",
			sales_invoice="RET-001",
			modification_code=None,
		)
		original_ecf = frappe._dict(
			name="ECF-001",
			encf="E320000000001",
			issue_date="2026-12-01",
			grand_total=1180,
			buyer_rnc="",
			buyer_foreign_id="PASSPORT-123",
			buyer_name="Cliente original",
		)
		fake_frappe = make_fake_frappe()
		fake_frappe.get_cached_doc.return_value = return_invoice

		with (
			patch.object(credit_notes, "frappe", fake_frappe),
			patch.object(credit_notes, "_get_invoice_ecf_document", return_value=original_ecf),
		):
			credit_notes.prepare_ecf_credit_note_document(document)

		self.assertEqual(document.modified_ecf_document, "ECF-001")
		self.assertEqual(document.modified_ecf_encf, "E320000000001")
		self.assertEqual(document.modified_ecf_issue_date, "2026-12-01")
		self.assertEqual(document.modified_ecf_total, 1180)
		self.assertEqual(document.buyer_rnc, "")
		self.assertEqual(document.buyer_foreign_id, "PASSPORT-123")
		self.assertEqual(document.buyer_name, "Cliente original")
		self.assertEqual(document.modification_code, credit_notes.MODIFICATION_CODE_AMOUNT)
		self.assertEqual(document.modification_reason, "Productos devueltos por el cliente")

	def test_full_return_uses_total_annulment_modification_code(self):
		return_invoice = frappe._dict(
			name="RET-001",
			is_return=1,
			return_against="INV-001",
			grand_total=-1180,
		)
		document = frappe._dict(ecf_type="34", sales_invoice="RET-001")
		original_ecf = frappe._dict(
			name="ECF-001", encf="E310000000001", issue_date="2026-12-01", grand_total=1180
		)
		fake_frappe = make_fake_frappe()
		fake_frappe.get_cached_doc.return_value = return_invoice

		with (
			patch.object(credit_notes, "frappe", fake_frappe),
			patch.object(credit_notes, "_get_invoice_ecf_document", return_value=original_ecf),
		):
			credit_notes.prepare_ecf_credit_note_document(document)

		self.assertEqual(document.modification_code, credit_notes.MODIFICATION_CODE_FULL_ANNULMENT)

	def test_credit_note_xml_callback_is_removed_from_pos_emission(self):
		from pos_next import hooks

		self.assertFalse(hasattr(credit_notes, "generate_credit_note_xml"))
		self.assertNotIn(
			"pos_next.api.credit_notes.generate_credit_note_xml",
			hooks.doc_events["Sales Invoice"]["on_submit"],
		)

	def test_pos_debit_note_preparation_uses_native_non_stock_document(self):
		from dgii_encf.dgii_encf.doctype.ecf_document import debit_note_utils

		doc = frappe._dict(
			doctype="Sales Invoice",
			is_debit_note=1,
			is_return=0,
			return_against="INV-001",
			company="Company A",
			customer="Customer A",
			pos_profile="POS Profile A",
			remarks="Ajuste de monto",
			flags=frappe._dict(pos_next_ecf_debit_note=1),
			items=[],
		)
		original = frappe._dict(
			name="INV-001", docstatus=1, company="Company A", customer="Customer A"
		)
		original_ecf = frappe._dict(name="ECF-001", ecf_type="31")
		fake_frappe = make_fake_frappe()
		fake_frappe.db.get_value.return_value = "Company A"
		fake_frappe.get_cached_doc.return_value = original

		with (
			patch.object(credit_notes, "frappe", fake_frappe),
			patch.object(credit_notes, "_ecf_app_available", return_value=True),
			patch.object(credit_notes, "_available_sequences", return_value={"33"}),
			patch.object(credit_notes, "_get_invoice_ecf_document", return_value=original_ecf),
			patch.object(debit_note_utils, "validate_debit_note_source"),
			patch.object(
				debit_note_utils,
				"prepare_debit_note_document",
				side_effect=lambda note, source, ecf: note.update(
					{
						"is_pos": 0,
						"update_stock": 0,
						"payments": [],
						"pos_profile": None,
					}
				),
			),
		):
			credit_notes.prepare_sales_invoice_debit_note(doc)

		self.assertEqual(doc.dgii_ecf_type, "33")
		self.assertEqual(doc.dgii_modified_ecf_document, "ECF-001")
		self.assertEqual(doc.dgii_modification_code, credit_notes.MODIFICATION_CODE_AMOUNT)
		self.assertEqual(doc.dgii_modification_reason, "Ajuste de monto")
		self.assertEqual(doc.is_pos, 0)
		self.assertEqual(doc.update_stock, 0)
		self.assertEqual(doc.payments, [])
		self.assertEqual(doc.flags.pos_next_ecf_debit_note_profile, "POS Profile A")

	def test_debit_note_requires_reason_and_valid_sequence(self):
		doc = frappe._dict(
			doctype="Sales Invoice",
			is_debit_note=1,
			is_return=0,
			return_against="INV-001",
			company="Company A",
			customer="Customer A",
			pos_profile="POS Profile A",
			flags=frappe._dict(pos_next_ecf_debit_note=1),
			remarks="",
			payments=[],
			update_stock=0,
		)
		original = frappe._dict(
			name="INV-001", docstatus=1, company="Company A", customer="Customer A"
		)
		original_ecf = frappe._dict(name="ECF-001", ecf_type="31")
		fake_frappe = make_fake_frappe()
		fake_frappe.db.get_value.return_value = "Company A"
		fake_frappe.get_cached_doc.return_value = original

		with (
			patch.object(credit_notes, "frappe", fake_frappe),
			patch.object(credit_notes, "_", side_effect=lambda message: message),
			patch.object(credit_notes, "_ecf_app_available", return_value=True),
			patch.object(credit_notes, "_available_sequences", return_value=set()),
		):
			with self.assertRaisesRegex(ValueError, "No active DGII sequence"):
				credit_notes._get_pos_debit_note_context(doc)

		with (
			patch.object(credit_notes, "frappe", fake_frappe),
			patch.object(credit_notes, "_", side_effect=lambda message: message),
		):
			with self.assertRaisesRegex(ValueError, "Enter the reason"):
				credit_notes._set_debit_note_invoice_fields(doc, original_ecf)

		doc.dgii_modification_reason = "x" * 91
		with (
			patch.object(credit_notes, "frappe", fake_frappe),
			patch.object(credit_notes, "_", side_effect=lambda message: message),
		):
			with self.assertRaisesRegex(ValueError, "cannot exceed 90 characters"):
				credit_notes._set_debit_note_invoice_fields(doc, original_ecf)

	def test_debit_note_rejects_source_from_another_company_or_customer(self):
		for fieldname, value in (("company", "Company B"), ("customer", "Customer B")):
			with self.subTest(fieldname=fieldname):
				doc = frappe._dict(
					doctype="Sales Invoice",
					is_debit_note=1,
					is_return=0,
					return_against="INV-001",
					company="Company A",
					customer="Customer A",
					pos_profile="POS Profile A",
				)
				original = frappe._dict(
					name="INV-001", docstatus=1, company="Company A", customer="Customer A"
				)
				setattr(original, fieldname, value)
				fake_frappe = make_fake_frappe()
				fake_frappe.db.get_value.return_value = "Company A"
				fake_frappe.get_cached_doc.return_value = original

				with (
					patch.object(credit_notes, "frappe", fake_frappe),
					patch.object(credit_notes, "_", side_effect=lambda message: message),
					patch.object(credit_notes, "_ecf_app_available", return_value=True),
					patch.object(credit_notes, "_available_sequences", return_value={"33"}),
				):
					with self.assertRaisesRegex(ValueError, "same company and customer"):
						credit_notes._get_pos_debit_note_context(doc)

	def test_debit_note_validation_rejects_payments_and_stock_movements(self):
		original = frappe._dict(
			name="INV-001", docstatus=1, company="Company A", customer="Customer A"
		)
		original_ecf = frappe._dict(name="ECF-001", ecf_type="31")
		for fieldname, value in (("payments", [frappe._dict(amount=10)]), ("update_stock", 1)):
			with self.subTest(fieldname=fieldname):
				doc = frappe._dict(
					doctype="Sales Invoice",
					is_debit_note=1,
					is_return=0,
					return_against="INV-001",
					company="Company A",
					customer="Customer A",
					dgii_modification_reason="Monto adicional",
					payments=[],
					update_stock=0,
					flags=frappe._dict(
						pos_next_ecf_debit_note_profile="POS Profile A"
					),
				)
				setattr(doc, fieldname, value)
				fake_frappe = make_fake_frappe()

				with (
					patch.object(credit_notes, "frappe", fake_frappe),
					patch.object(credit_notes, "_", side_effect=lambda message: message),
					patch.object(credit_notes, "_get_pos_debit_note_context", return_value=(original, original_ecf)),
				):
					with self.assertRaisesRegex(ValueError, "cannot create POS payments or stock movements"):
						credit_notes.validate_sales_invoice_debit_note(doc)

	def test_debit_note_authorization_uses_its_own_action_and_profile_flag(self):
		doc = frappe._dict(
			doctype="Sales Invoice",
			is_debit_note=1,
			is_return=0,
			return_against="INV-001",
			grand_total=25,
			flags=frappe._dict(
				pos_next_ecf_debit_note=1,
				pos_next_ecf_debit_note_profile="POS Profile A",
			),
		)
		action = registry.get("Sales Invoice Debit Note")

		self.assertTrue(gate.is_pos_document(doc))
		self.assertTrue(action.applies(doc))
		context = gate.context_from_doc(doc)
		self.assertEqual(context["pos_profile"], "POS Profile A")
		self.assertEqual(
			action.binding(context),
			{"pos_profile": "POS Profile A", "return_against": "INV-001", "amount": 25.0},
		)

	def test_print_data_contains_return_and_modified_ecf_references(self):
		fake_frappe = make_fake_frappe()
		fake_frappe.get_all = Mock()
		fake_frappe.get_all.return_value = [
			frappe._dict(
				name="ECF-34-1",
				encf="E340000000001",
				dgii_status="Aceptado",
				track_id="TRACK-1",
				modified_ecf_document="ECF-31-1",
				modified_ecf_encf="E310000000001",
				modification_code="3",
				modification_reason="Productos devueltos",
			)
		]
		fake_frappe.db.get_value.return_value = "ACC-SINV-2026-00017"

		with (
			patch.object(credit_notes, "frappe", fake_frappe),
			patch.object(credit_notes, "_ecf_app_available", return_value=True),
		):
			result = credit_notes.get_credit_note_print_data("ACC-SINV-2026-00033")

		self.assertEqual(result["dgii_encf"], "E340000000001")
		self.assertEqual(result["dgii_modified_invoice"], "ACC-SINV-2026-00017")
		self.assertEqual(result["dgii_modified_ecf_encf"], "E310000000001")

	def test_credit_note_list_is_scoped_to_profile_and_bounds_pagination(self):
		fake_frappe = make_fake_frappe()
		fake_frappe.db.exists.side_effect = [True, True]
		fake_frappe.db.table_exists.return_value = True
		fake_frappe.db.sql.side_effect = [
			[frappe._dict(total_count=1)],
			[frappe._dict(ecf_document="ECF-34-1", encf="E340000000001")],
		]
		fake_frappe.session = SimpleNamespace(user="pos.cashier@example.test")

		with patch.object(credit_notes, "frappe", fake_frappe):
			result = credit_notes.get_pos_credit_notes(
				pos_profile="POSNEXT", search="E340000000001", limit=500, start=-10
			)

		self.assertEqual(result["total_count"], 1)
		self.assertEqual(result["limit"], 100)
		self.assertEqual(result["start"], 0)
		self.assertIn("si.pos_profile = %(pos_profile)s", fake_frappe.db.sql.call_args_list[0].args[0])
		self.assertEqual(fake_frappe.db.sql.call_args_list[0].args[1]["pos_profile"], "POSNEXT")
		self.assertEqual(fake_frappe.db.sql.call_args_list[0].args[1]["search"], "%E340000000001%")

	def test_debit_note_sources_require_type_33_sequence_and_list_only_e_cf_invoices(self):
		fake_frappe = make_fake_frappe()
		fake_frappe.db.get_value.return_value = "Company A"
		fake_frappe.db.exists.return_value = True
		fake_frappe.db.sql.return_value = [
			frappe._dict(name="SINV-001", ecf_type="31", status="Aceptado")
		]
		fake_frappe.session = SimpleNamespace(user="pos.cashier@example.test")

		with (
			patch.object(credit_notes, "frappe", fake_frappe),
			patch.object(credit_notes, "_ecf_app_available", return_value=True),
			patch.object(credit_notes, "_available_sequences", return_value={"33"}),
		):
			result = credit_notes.get_pos_debit_note_sources(
				"POS Profile A", search="SINV-001", limit=500, start=-3
			)

		self.assertEqual(result[0].name, "SINV-001")
		query, params = fake_frappe.db.sql.call_args.args
		self.assertIn("ecf.ecf_type IN ('31', '32', '44', '45')", query)
		self.assertIn("si.docstatus = 1", query)
		self.assertEqual(params["company"], "Company A")
		self.assertEqual(params["search"], "%SINV-001%")
		self.assertEqual(params["limit"], 100)
		self.assertEqual(params["start"], 0)

	def test_debit_note_status_is_read_from_its_ecf_document(self):
		fake_frappe = make_fake_frappe()
		fake_frappe.get_all = Mock(
			return_value=[
				frappe._dict(
					name="ECF-33-1",
					encf="E330000000001",
					dgii_status="Aceptado",
					track_id="TRACK-33",
					modified_ecf_document="ECF-31-1",
					modified_ecf_encf="E310000000001",
					modification_code="3",
					modification_reason="Ajuste de monto",
				)
			]
		)
		fake_frappe.db.get_value.return_value = "SINV-ORIGINAL"

		with (
			patch.object(credit_notes, "frappe", fake_frappe),
			patch.object(credit_notes, "_ecf_app_available", return_value=True),
		):
			result = credit_notes.get_debit_note_print_data("SINV-DEBIT")

		self.assertEqual(result["dgii_encf"], "E330000000001")
		self.assertEqual(result["dgii_ecf_track_id"], "TRACK-33")
		self.assertEqual(result["dgii_modified_invoice"], "SINV-ORIGINAL")
		self.assertEqual(
			fake_frappe.get_all.call_args.kwargs["filters"],
			{"sales_invoice": "SINV-DEBIT", "ecf_type": "33"},
		)


if __name__ == "__main__":
	unittest.main()