import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import frappe

from pos_next.api import credit_notes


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
			encf="E310000000001",
			issue_date="2026-12-01",
			grand_total=1180,
		)
		fake_frappe = make_fake_frappe()
		fake_frappe.get_cached_doc.return_value = return_invoice

		with (
			patch.object(credit_notes, "frappe", fake_frappe),
			patch.object(credit_notes, "_get_invoice_ecf_document", return_value=original_ecf),
		):
			credit_notes.prepare_ecf_credit_note_document(document)

		self.assertEqual(document.modified_ecf_document, "ECF-001")
		self.assertEqual(document.modified_ecf_encf, "E310000000001")
		self.assertEqual(document.modified_ecf_issue_date, "2026-12-01")
		self.assertEqual(document.modified_ecf_total, 1180)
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

	def test_existing_generated_xml_is_not_generated_twice(self):
		invoice = frappe._dict(
			doctype="Sales Invoice", name="RET-001", is_return=1, dgii_ecf_type="34"
		)
		ecf_document = frappe._dict(name="E340000000001", ecf_type="34")
		fake_frappe = make_fake_frappe()
		fake_frappe.db.get_value.return_value = "/private/generated.xml"

		with (
			patch.object(credit_notes, "frappe", fake_frappe),
			patch.object(credit_notes, "_ecf_app_available", return_value=True),
			patch.object(credit_notes, "_get_invoice_ecf_document", return_value=ecf_document),
		):
			result = credit_notes.generate_credit_note_xml(invoice)

		self.assertEqual(result, "E340000000001")

	def test_missing_xml_uses_dgii_encf_local_generator(self):
		from dgii_encf.dgii_encf.doctype.ecf_document import ecf_document as ecf_document_api

		invoice = frappe._dict(
			doctype="Sales Invoice", name="RET-001", is_return=1, dgii_ecf_type="34"
		)
		ecf_document = frappe._dict(name="E340000000001", ecf_type="34")
		fake_frappe = make_fake_frappe()
		fake_frappe.db.get_value.side_effect = [None, "/private/generated.xml"]

		with (
			patch.object(credit_notes, "frappe", fake_frappe),
			patch.object(credit_notes, "_ecf_app_available", return_value=True),
			patch.object(credit_notes, "_get_invoice_ecf_document", return_value=ecf_document),
			patch.object(ecf_document_api, "generate_ecf_xml_for_document") as generate_xml,
		):
			result = credit_notes.generate_credit_note_xml(invoice)

		self.assertEqual(result, "E340000000001")
		generate_xml.assert_called_once_with("E340000000001")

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


if __name__ == "__main__":
	unittest.main()