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

	def test_pos_return_preparation_delegates_to_dgii_encf(self):
		return_invoice = frappe._dict(
			doctype="Sales Invoice", is_return=1, is_pos=1, return_against="INV-001"
		)
		api = SimpleNamespace(
			prepare_pos_credit_note=Mock(side_effect=lambda invoice: invoice.update(dgii_ecf_type="34"))
		)

		with patch.object(credit_notes, "_get_ecf_api", return_value=api):
			credit_notes.prepare_sales_invoice_credit_note(return_invoice)

		self.assertEqual(return_invoice.dgii_ecf_type, "34")
		api.prepare_pos_credit_note.assert_called_once_with(return_invoice)

	def test_pos_return_passes_native_document_to_central_note_preparation(self):
		return_invoice = frappe._dict(
			doctype="Sales Invoice",
			is_return=1,
			is_pos=1,
			return_against="INV-001",
			items=[frappe._dict(item_code="ITEM-1")],
		)
		api = SimpleNamespace(prepare_pos_credit_note=Mock())

		with patch.object(credit_notes, "_get_ecf_api", return_value=api):
			credit_notes.prepare_sales_invoice_credit_note(return_invoice)

		api.prepare_pos_credit_note.assert_called_once_with(return_invoice)

	def test_regular_return_is_not_sent_to_pos_credit_note_api(self):
		return_invoice = frappe._dict(
			doctype="Sales Invoice", is_return=1, pos_profile=None, return_against="INV-001"
		)
		api = SimpleNamespace(prepare_pos_credit_note=Mock())

		with patch.object(credit_notes, "_get_ecf_api", return_value=api):
			credit_notes.prepare_sales_invoice_credit_note(return_invoice)

		api.prepare_pos_credit_note.assert_not_called()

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
			doctype="Sales Invoice", is_return=1, is_pos=1, return_against="INV-001", dgii_ecf_type="34"
		)
		fake_frappe = make_fake_frappe()

		with (
			patch.object(credit_notes, "frappe", fake_frappe),
			patch.object(credit_notes, "_", side_effect=lambda message: message),
			patch.object(credit_notes, "_get_ecf_api", return_value=None),
		):
			with self.assertRaisesRegex(ValueError, "Install and migrate dgii_encf"):
				credit_notes.prepare_sales_invoice_credit_note(return_invoice)

	def test_credit_note_validation_is_owned_by_dgii_encf(self):
		return_invoice = frappe._dict(
			doctype="Sales Invoice", is_return=1, return_against="INV-001", dgii_ecf_type="34"
		)
		api = SimpleNamespace(validate_pos_credit_note=Mock())

		with patch.object(credit_notes, "_get_ecf_api", return_value=api):
			credit_notes.validate_sales_invoice_credit_note(return_invoice)

		api.validate_pos_credit_note.assert_not_called()

	def test_credit_note_buyer_identity_policy_uses_central_api_and_invoice_currency(self):
		original = frappe._dict(base_grand_total=250000)
		original_ecf = frappe._dict(ecf_type="32", grand_total=249999.99, currency="USD")
		api = SimpleNamespace(requires_buyer_tax_id=Mock(return_value=False))

		with patch.object(credit_notes, "_get_ecf_api", return_value=api):
			self.assertFalse(credit_notes._credit_note_requires_buyer_identity(original, original_ecf))

		api.requires_buyer_tax_id.assert_called_once_with("32", 250000)

	def test_credit_note_source_validation_does_not_duplicate_central_policy(self):
		return_invoice = frappe._dict(
			doctype="Sales Invoice", is_return=1, return_against="INV-001", dgii_ecf_type="34"
		)
		api = SimpleNamespace(prepare_pos_credit_note=Mock())

		with patch.object(credit_notes, "_get_ecf_api", return_value=api):
			credit_notes.validate_sales_invoice_credit_note(return_invoice)

		api.prepare_pos_credit_note.assert_not_called()

	def test_pos_return_hook_passes_the_untyped_return_to_dgii_encf(self):
		return_invoice = frappe._dict(
			doctype="Sales Invoice",
			is_return=1,
			is_pos=1,
			return_against="INV-001",
		)
		api = SimpleNamespace(
			prepare_pos_credit_note=Mock(side_effect=lambda invoice: invoice.update(dgii_ecf_type="34"))
		)

		with patch.object(credit_notes, "_get_ecf_api", return_value=api):
			credit_notes.prepare_sales_invoice_credit_note(return_invoice)

		self.assertEqual(return_invoice.dgii_ecf_type, "34")
		api.prepare_pos_credit_note.assert_called_once_with(return_invoice)

	def test_ecf_document_preparation_delegates_to_central_api(self):
		document = frappe._dict(ecf_type="34", sales_invoice="RET-001")
		api = SimpleNamespace(prepare_ecf_note_document=Mock(return_value={"prepared": True}))

		with patch.object(credit_notes, "_get_ecf_api", return_value=api):
			result = credit_notes.prepare_ecf_credit_note_document(document, "before_insert")

		self.assertEqual(result, {"prepared": True})
		api.prepare_ecf_note_document.assert_called_once_with(document, "before_insert")

	def test_credit_note_document_fields_are_not_recomputed_in_posnext(self):
		document = frappe._dict(ecf_type="34", sales_invoice="RET-001")
		api = SimpleNamespace(prepare_ecf_note_document=Mock())

		with patch.object(credit_notes, "_get_ecf_api", return_value=api):
			credit_notes.prepare_ecf_credit_note_document(document)

		api.prepare_ecf_note_document.assert_called_once_with(document, None)

	def test_credit_note_xml_callback_is_removed_from_pos_emission(self):
		from pos_next import hooks

		self.assertFalse(hasattr(credit_notes, "generate_credit_note_xml"))
		self.assertNotIn(
			"pos_next.api.credit_notes.generate_credit_note_xml",
			hooks.doc_events["Sales Invoice"]["on_submit"],
		)

	def test_pos_debit_note_preparation_uses_native_non_stock_document(self):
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
		api = SimpleNamespace(prepare_pos_debit_note_draft=Mock())

		with patch.object(credit_notes, "_get_ecf_api", return_value=api):
			credit_notes.prepare_sales_invoice_debit_note(doc)

		self.assertEqual(doc.dgii_modification_reason, "Ajuste de monto")
		self.assertEqual(doc.flags.pos_next_ecf_debit_note_profile, "POS Profile A")
		api.prepare_pos_debit_note_draft.assert_called_once_with(doc, "POS Profile A")

	def test_debit_note_source_and_reason_validation_are_delegated(self):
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
		fake_frappe = make_fake_frappe()
		fake_frappe.db.get_value.return_value = "Company A"
		api = SimpleNamespace(
			get_note_source_context=Mock(
				return_value=(frappe._dict(name="INV-001"), frappe._dict(name="ECF-001"))
			),
			prepare_pos_debit_note=Mock(),
		)

		with (
			patch.object(credit_notes, "frappe", fake_frappe),
			patch.object(credit_notes, "_get_ecf_api", return_value=api),
		):
			original, original_ecf = credit_notes._get_pos_debit_note_context(doc)
			credit_notes._set_debit_note_invoice_fields(doc, original_ecf)

		self.assertEqual(original.name, "INV-001")
		api.get_note_source_context.assert_called_once_with("INV-001", "Company A", "Customer A", "33")
		api.prepare_pos_debit_note.assert_called_once_with(doc, "POS Profile A")

	def test_debit_note_profile_and_original_context_are_forwarded_to_central_api(self):
		doc = frappe._dict(
			doctype="Sales Invoice",
			is_debit_note=1,
			is_return=0,
			return_against="INV-001",
			company="Company A",
			customer="Customer A",
			pos_profile="POS Profile A",
			flags=frappe._dict(),
		)
		fake_frappe = make_fake_frappe()
		fake_frappe.db.get_value.return_value = "Company A"
		api = SimpleNamespace(
			get_note_source_context=Mock(return_value=(frappe._dict(), frappe._dict()))
		)

		with (
			patch.object(credit_notes, "frappe", fake_frappe),
			patch.object(credit_notes, "_get_ecf_api", return_value=api),
		):
			credit_notes._get_pos_debit_note_context(doc)

		api.get_note_source_context.assert_called_once_with("INV-001", "Company A", "Customer A", "33")
		self.assertEqual(doc.flags.pos_next_ecf_debit_note_profile, "POS Profile A")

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
				fake_frappe = make_fake_frappe()
				fake_frappe.db.get_value.return_value = "Company A"
				api = SimpleNamespace(
					get_note_source_context=Mock(
						side_effect=ValueError("The source must belong to the same company and customer.")
					)
				)

				with (
					patch.object(credit_notes, "frappe", fake_frappe),
					patch.object(credit_notes, "_", side_effect=lambda message: message),
					patch.object(credit_notes, "_get_ecf_api", return_value=api),
				):
					with self.assertRaisesRegex(ValueError, "same company and customer"):
						credit_notes._get_pos_debit_note_context(doc)

	def test_debit_note_validation_rejects_payments_and_stock_movements(self):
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
				api = SimpleNamespace(
					validate_pos_debit_note=Mock(
						side_effect=ValueError("cannot create POS payments or stock movements")
					)
				)

				with (
					patch.object(credit_notes, "_get_ecf_api", return_value=api),
				):
					with self.assertRaisesRegex(ValueError, "cannot create POS payments or stock movements"):
						credit_notes.validate_sales_invoice_debit_note(doc)

				api.validate_pos_debit_note.assert_called_once_with(doc, "POS Profile A")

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

	def test_print_data_for_credit_note_comes_from_central_api(self):
		result_data = {"dgii_encf": "E340000000001", "modified_ecf_encf": "E310000000001"}
		api = SimpleNamespace(get_note_print_data=Mock(return_value=result_data))

		with patch.object(credit_notes, "_get_ecf_api", return_value=api):
			result = credit_notes.get_credit_note_print_data("ACC-SINV-2026-00033")

		self.assertEqual(result, result_data)
		api.get_note_print_data.assert_called_once_with("ACC-SINV-2026-00033", "34")

	def test_credit_note_list_delegates_profile_and_pagination_to_central_api(self):
		result_data = {"credit_notes": [{"encf": "E340000000001"}], "total_count": 1}
		api = SimpleNamespace(get_pos_credit_notes=Mock(return_value=result_data))

		with (
			patch.object(credit_notes, "_assert_pos_profile_access"),
			patch.object(credit_notes, "_get_ecf_api", return_value=api),
		):
			result = credit_notes.get_pos_credit_notes(
				pos_profile="POSNEXT", search="E340000000001", limit=500, start=-10
			)

		self.assertEqual(result, result_data)
		api.get_pos_credit_notes.assert_called_once_with("POSNEXT", "E340000000001", 500, -10)

	def test_debit_note_source_listing_uses_central_capabilities_and_search(self):
		fake_frappe = make_fake_frappe()
		fake_frappe.db.get_value.return_value = "Company A"
		rows = [frappe._dict(name="SINV-001", ecf_type="31", status="Aceptado")]
		api = SimpleNamespace(
			get_capabilities=Mock(return_value={"available_types": ["33"]}),
			get_note_source_invoices=Mock(return_value=rows),
		)

		with (
			patch.object(credit_notes, "frappe", fake_frappe),
			patch.object(credit_notes, "_assert_pos_profile_access"),
			patch.object(credit_notes, "_get_ecf_api", return_value=api),
		):
			result = credit_notes.get_pos_debit_note_sources(
				"POS Profile A", search="SINV-001", limit=500, start=-3
			)

		self.assertEqual(result, rows)
		api.get_capabilities.assert_called_once_with(
			"Company A", pos_profile="POS Profile A", operation="debit_note"
		)
		api.get_note_source_invoices.assert_called_once_with(
			"Company A", "SINV-001", 500, -3, "POS Profile A"
		)

	def test_debit_note_print_data_uses_central_note_resolver(self):
		result_data = {"dgii_encf": "E330000000001", "status": "Aceptado"}
		api = SimpleNamespace(get_note_print_data=Mock(return_value=result_data))

		with patch.object(credit_notes, "_get_ecf_api", return_value=api):
			result = credit_notes.get_debit_note_print_data("SINV-DEBIT")

		self.assertEqual(result, result_data)
		api.get_note_print_data.assert_called_once_with("SINV-DEBIT", "33")


if __name__ == "__main__":
	unittest.main()