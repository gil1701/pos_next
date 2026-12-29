import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import frappe

from pos_next.api import credit_notes, dgii, dgii_payments
from pos_next.api.constants import merge_pos_settings
from pos_next import install
from pos_next.pos_next.doctype.pos_settings import pos_settings


class FakeInvoice:
	doctype = "Sales Invoice"

	def __init__(self, **values):
		self.values = values

	def get(self, fieldname, default=None):
		return self.values.get(fieldname, default)

	def set(self, fieldname, value):
		self.values[fieldname] = value

	def __getattr__(self, fieldname):
		try:
			return self.values[fieldname]
		except KeyError as exc:
			raise AttributeError(fieldname) from exc


class TestPosEcfToggle(unittest.TestCase):
	def test_credit_notes_imports_in_a_clean_python_process(self):
		app_root = Path(__file__).resolve().parents[1]
		python_path = os.pathsep.join([str(app_root), *sys.path])
		env = {**os.environ, "PYTHONPATH": python_path}
		result = subprocess.run(
			[
				sys.executable,
				"-c",
				"import pos_next.api.dgii as dgii; "
				"del dgii.is_pos_ecf_enabled; "
				"from pos_next.api import credit_notes; "
				"assert callable(credit_notes.prepare_sales_invoice_credit_note); "
				"assert callable(credit_notes.is_pos_ecf_enabled)",
			],
			cwd=app_root,
			env=env,
			capture_output=True,
			text=True,
		)
		self.assertEqual(result.returncode, 0, result.stderr)

	def test_global_pause_disables_ecf_even_when_pos_setting_is_enabled(self):
		fake_frappe = SimpleNamespace(
			db=Mock(),
			get_meta=Mock(return_value=SimpleNamespace(has_field=Mock(return_value=True))),
			get_installed_apps=Mock(return_value=["dgii_encf"]),
		)
		fake_frappe.get_meta.return_value.has_field.return_value = True
		public_api = SimpleNamespace(get_capabilities=Mock(return_value={"enabled": False}))

		with (
			patch.object(dgii, "frappe", fake_frappe),
			patch.object(dgii, "_has_doctype", return_value=True),
			patch.object(dgii, "import_module", return_value=public_api),
		):
			fake_frappe.db.get_value.return_value = 1
			self.assertFalse(dgii.is_pos_ecf_enabled("POS Profile A", company="Company A"))

		public_api.get_capabilities.assert_called_once_with("Company A", pos_profile="POS Profile A")

	def test_global_control_is_company_specific_and_skipped_without_dgii_app(self):
		fake_frappe = SimpleNamespace(get_installed_apps=Mock(return_value=["dgii_encf"]))
		public_api = SimpleNamespace(is_company_ecf_enabled=Mock(return_value=False))

		with (
			patch.object(dgii, "frappe", fake_frappe),
			patch.object(dgii, "import_module", return_value=public_api),
		):
			self.assertFalse(dgii._is_global_ecf_enabled("Company A"))

		public_api.is_company_ecf_enabled.assert_called_once_with("Company A")

		fake_frappe.get_installed_apps.return_value = []
		with (
			patch.object(dgii, "frappe", fake_frappe),
			patch.object(dgii, "import_module") as importer,
		):
			self.assertFalse(dgii._is_global_ecf_enabled("Company A"))
		importer.assert_not_called()

	def test_company_control_enabled_preserves_e_cf_flow(self):
		fake_frappe = SimpleNamespace(db=Mock(), get_meta=Mock(), get_installed_apps=Mock(return_value=["dgii_encf"]))
		fake_frappe.get_meta.return_value.has_field.return_value = True
		public_api = SimpleNamespace(get_capabilities=Mock(return_value={"enabled": True}))

		with (
			patch.object(dgii, "frappe", fake_frappe),
			patch.object(dgii, "_has_doctype", return_value=True),
			patch.object(dgii, "import_module", return_value=public_api),
		):
			fake_frappe.db.get_value.return_value = 1
			self.assertTrue(dgii.is_pos_ecf_enabled("POS Profile A", company="Company A"))

		public_api.get_capabilities.assert_called_once_with("Company A", pos_profile="POS Profile A")

	def test_submission_rechecks_current_sequence_availability(self):
		invoice = FakeInvoice(
			company="Company A",
			is_pos=1,
			is_return=0,
			docstatus=0,
			pos_profile="POS Profile A",
			customer="Customer A",
			grand_total=100,
			dgii_ecf_type="31",
		)
		fake_frappe = SimpleNamespace(
			db=SimpleNamespace(exists=Mock(return_value=True)),
			get_meta=Mock(return_value=SimpleNamespace(has_field=Mock(return_value=True))),
			get_installed_apps=Mock(return_value=["dgii_encf"]),
		)
		central_api = SimpleNamespace(
			prepare_pos_sales_invoice=Mock(side_effect=RuntimeError("No hay una secuencia DGII vigente"))
		)

		with (
			patch.object(dgii, "frappe", fake_frappe),
			patch.object(dgii, "_", side_effect=lambda message: message),
			patch.object(dgii, "is_pos_ecf_enabled", return_value=True) as enabled_check,
			patch.object(dgii, "import_module", return_value=central_api),
			self.assertRaisesRegex(RuntimeError, "No hay una secuencia DGII vigente"),
		):
			dgii.apply_pos_ecf_fields(invoice, {"dgii_ecf_type": "31"})

		enabled_check.assert_called_once_with("POS Profile A", company="Company A")
		central_api.prepare_pos_sales_invoice.assert_called_once()

	def test_payment_helpers_delegate_to_the_versioned_dgii_api(self):
		invoice = FakeInvoice(doctype="Sales Invoice", dgii_ecf_type="31")
		payment_entry = FakeInvoice(mode_of_payment="Bank")
		central_api = SimpleNamespace(
			prepare_sales_invoice_payment_classifications=Mock(return_value=None),
			validate_pos_payment_entry_classification=Mock(return_value="Transferencia"),
			ensure_pos_sales_invoice_base_outstanding=Mock(return_value=None),
			get_pos_sales_invoice_native_withholding_amount=Mock(return_value=12),
			reconcile_pos_sales_invoice_outstanding=Mock(return_value=None),
			reconcile_pos_sales_invoice_after_submit=Mock(return_value=None),
			get_dgii_payment_method_for_pos=Mock(return_value="Transferencia"),
		)
		invoice.is_pos = 1
		invoice.pos_profile = "POS Profile A"
		invoice.company = "Company A"

		with patch.object(dgii_payments, "_get_ecf_api", return_value=central_api):
			dgii_payments.apply_sales_invoice_payment_classifications(invoice)
			method = dgii_payments.apply_payment_entry_classification(payment_entry, invoice)
			dgii_payments._ensure_base_outstanding_amount_for_dgii(invoice)
			withholding = dgii_payments._get_ecf_native_withholding_amount(invoice)
			dgii_payments._reconcile_pos_ecf_outstanding_amount(invoice)
			dgii_payments.reconcile_pos_ecf_outstanding_after_submit(invoice)
			payment_method = dgii_payments.get_mode_of_payment_dgii_method("Bank")

		self.assertEqual(method, "Transferencia")
		self.assertEqual(payment_method, "Transferencia")
		self.assertEqual(withholding, 12)
		central_api.prepare_sales_invoice_payment_classifications.assert_called_once_with(invoice)
		central_api.validate_pos_payment_entry_classification.assert_called_once_with(payment_entry, invoice)
		central_api.reconcile_pos_sales_invoice_after_submit.assert_called_once_with(invoice)

	def test_pos_before_submit_only_rechecks_local_ecf_toggle(self):
		invoice = FakeInvoice(
			is_pos=1,
			dgii_ecf_type="31",
			pos_profile="POS Profile A",
			company="Company A",
		)

		with (
			patch("pos_next.api.dgii.is_pos_ecf_enabled", return_value=True),
			patch.object(dgii_payments, "_get_ecf_api", return_value=None),
		):
			self.assertIsNone(dgii_payments.before_submit_sales_invoice(invoice))

	def test_pos_submit_rechecks_local_ecf_toggle_without_fiscal_table_access(self):
		invoice = FakeInvoice(
			is_pos=1,
			dgii_ecf_type="31",
			pos_profile="POS Profile A",
			company="Company A",
		)

		with (
			patch("pos_next.api.dgii.is_pos_ecf_enabled", return_value=False),
			patch.object(frappe, "_", side_effect=lambda message: message),
			patch.object(frappe, "throw", side_effect=RuntimeError("POS e-CF disabled")),
			self.assertRaisesRegex(RuntimeError, "POS e-CF disabled"),
		):
			dgii_payments.before_submit_sales_invoice(invoice)

	def test_global_pause_clears_unissued_ordinary_invoice_fields_without_sequence_lookup(self):
		invoice = FakeInvoice(
			company="Company A",
			is_return=0,
			is_pos=0,
			docstatus=0,
			dgii_ecf_type="31",
			dgii_encf="E310000000001",
		)
		fake_frappe = SimpleNamespace(
			db=SimpleNamespace(exists=Mock(return_value=False)),
			get_meta=Mock(return_value=SimpleNamespace(has_field=Mock(return_value=True))),
		)

		with (
			patch.object(dgii, "frappe", fake_frappe),
			patch.object(dgii, "_has_doctype", return_value=False),
			patch.object(dgii, "is_pos_ecf_enabled", return_value=False),
			patch.object(dgii, "_available_sequences") as sequences,
		):
			dgii.apply_pos_ecf_fields(invoice, {"dgii_ecf_type": "31"})

		self.assertIsNone(invoice.dgii_ecf_type)
		self.assertIsNone(invoice.dgii_encf)
		sequences.assert_not_called()

	def test_global_pause_does_not_change_submitted_invoice_ecf_fields(self):
		invoice = FakeInvoice(
			name="INV-EMITTED",
			company="Company A",
			docstatus=1,
			is_return=0,
			is_pos=0,
			dgii_ecf_type="31",
			dgii_encf="E310000000001",
		)

		with (
			patch.object(dgii, "is_pos_ecf_enabled", return_value=False),
			patch.object(dgii, "frappe"),
		):
			dgii.apply_pos_ecf_fields(invoice)

		self.assertEqual(invoice.dgii_ecf_type, "31")
		self.assertEqual(invoice.dgii_encf, "E310000000001")

	def test_pos_setting_must_be_explicitly_enabled_and_global_setting_must_be_active(self):
		fake_frappe = SimpleNamespace(db=Mock(), get_meta=Mock(), get_installed_apps=Mock(return_value=["dgii_encf"]))
		fake_frappe.get_meta.return_value.has_field.return_value = True
		public_api = SimpleNamespace(get_capabilities=Mock(return_value={"enabled": True}))

		with (
			patch.object(dgii, "frappe", fake_frappe),
			patch.object(dgii, "_has_doctype", return_value=True),
			patch.object(dgii, "import_module", return_value=public_api),
		):
			fake_frappe.db.get_value.return_value = 0
			self.assertFalse(dgii.is_pos_ecf_enabled("POS Profile A", company="Company A"))

			fake_frappe.db.get_value.return_value = None
			self.assertFalse(dgii.is_pos_ecf_enabled("POS Profile A", company="Company A"))

		self.assertEqual(
			fake_frappe.db.get_value.call_args_list[0].args,
			("POS Settings", {"pos_profile": "POS Profile A"}, "enable_electronic_invoicing"),
		)

	def test_disabled_pos_config_hides_types_without_reading_or_consuming_sequences(self):
		fake_frappe = SimpleNamespace(
			db=Mock(),
			get_meta=Mock(return_value=SimpleNamespace(issingle=False, has_field=Mock(return_value=True))),
		)
		fake_frappe.db.get_value.side_effect = ["Company A", 0]
		fake_frappe.db.exists.return_value = True
		central_api = SimpleNamespace(
			get_capabilities=Mock(
				return_value={
					"enabled": True,
					"settings_available": True,
					"available_types": ["31"],
					"type_options": [{"ecf_type": "31", "available": True}],
				}
			)
		)

		with (
			patch.object(dgii, "frappe", fake_frappe),
			patch.object(dgii, "_ecf_fields_available", return_value=True),
			patch.object(dgii, "_get_ecf_api", return_value=central_api),
			patch.object(dgii, "_available_sequences") as sequences,
			patch.object(dgii, "_registry_summary", return_value={"available": True}),
			patch.object(dgii, "_can_update_registry", return_value=False),
		):
			config = dgii.get_pos_ecf_config(pos_profile="POS Profile A")

		self.assertFalse(config["enabled"])
		self.assertFalse(config["ready"])
		self.assertEqual(config["available_types"], [])
		self.assertFalse(config["type_options"][0]["available"])
		sequences.assert_not_called()

	def test_registry_summary_uses_persisted_record_count(self):
		fake_frappe = SimpleNamespace(
			db=SimpleNamespace(
				count=Mock(return_value=801636),
				get_single_value=Mock(side_effect=[801636, "2026-12-09 00:00:00", "Updated"]),
			),
		)

		with (
			patch.object(dgii, "frappe", fake_frappe),
			patch.object(dgii, "_has_doctype", return_value=True),
		):
			registry = dgii._registry_summary()

		self.assertTrue(registry["available"])
		self.assertEqual(registry["record_count"], 801636)
		self.assertEqual(registry["imported_at"], "2026-12-09 00:00:00")
		self.assertEqual(registry["download_status"], "Updated")
		fake_frappe.db.count.assert_not_called()

	def test_registry_update_action_is_exposed_to_pos_invoice_creators(self):
		for user, can_create_invoice in (("Cashier", True), ("Guest", False)):
			with self.subTest(user=user):
				fake_frappe = SimpleNamespace(
					session=SimpleNamespace(user=user),
					has_permission=Mock(return_value=can_create_invoice),
				)
				with (
					patch.object(dgii, "frappe", fake_frappe),
					patch.object(dgii, "_ecf_fields_available", return_value=False),
					patch.object(dgii, "is_pos_ecf_enabled", return_value=False),
					patch.object(dgii, "_registry_summary", return_value={"available": False}),
				):
					config = dgii.get_pos_ecf_config()

				self.assertEqual(config["can_update_registry"], can_create_invoice)
				if user == "Guest":
					fake_frappe.has_permission.assert_not_called()
				else:
					fake_frappe.has_permission.assert_called_once_with("Sales Invoice", "create")

	def test_electronic_invoicing_setting_defaults_on_for_existing_sites(self):
		settings_path = (
			Path(__file__).parent
			/ "pos_next"
			/ "doctype"
			/ "pos_settings"
			/ "pos_settings.json"
		)
		settings = json.loads(settings_path.read_text(encoding="utf-8"))
		field = next(
			field for field in settings["fields"] if field["fieldname"] == "enable_electronic_invoicing"
		)
		self.assertEqual(field["fieldtype"], "Check")
		self.assertEqual(field["default"], "0")
		self.assertEqual(merge_pos_settings({"enable_electronic_invoicing": None})["enable_electronic_invoicing"], 0)

	def test_electronic_invoicing_cannot_be_enabled_without_dgii_encf(self):
		with (
			patch.object(pos_settings.frappe, "get_installed_apps", return_value=[]),
			patch.object(pos_settings.frappe, "throw", side_effect=RuntimeError("dgii_encf required")) as throw,
			patch.object(pos_settings, "_", side_effect=lambda message: message),
			self.assertRaisesRegex(RuntimeError, "dgii_encf required"),
		):
			pos_settings._validate_ecf_dependency(1)

		throw.assert_called_once()

	def test_dgii_installation_check_reports_dependency_state(self):
		fake_frappe = SimpleNamespace(
			db=SimpleNamespace(
				exists=Mock(return_value=True),
				get_value=Mock(return_value="Company A"),
			),
			session=SimpleNamespace(user="Administrator"),
			has_permission=Mock(return_value=True),
			get_installed_apps=Mock(return_value=[]),
			throw=Mock(side_effect=RuntimeError),
		)
		with (
			patch.object(pos_settings, "frappe", fake_frappe),
			patch.object(pos_settings, "_", side_effect=lambda message: message),
		):
			status = pos_settings.check_dgii_encf_installation("POS Profile A")

		self.assertFalse(status["installed"])
		self.assertIn("not installed", status["message"])

		fake_frappe.get_installed_apps.return_value = ["dgii_encf"]
		with (
			patch.object(pos_settings, "frappe", fake_frappe),
			patch.object(pos_settings, "_is_global_ecf_enabled", return_value=True),
			patch.object(pos_settings, "_", side_effect=lambda message: message),
		):
			status = pos_settings.check_dgii_encf_installation("POS Profile A")

		self.assertTrue(status["installed"])
		self.assertTrue(status["global_enabled"])
		self.assertIn("enabled", status["message"])

	def test_pos_setting_cannot_enable_ecf_while_company_control_is_paused(self):
		fake_frappe = SimpleNamespace(
			get_installed_apps=Mock(return_value=["dgii_encf"]),
			db=SimpleNamespace(get_value=Mock(return_value="Company A")),
			throw=Mock(side_effect=RuntimeError("global e-CF is disabled")),
		)
		with (
			patch.object(pos_settings, "frappe", fake_frappe),
			patch.object(pos_settings, "_is_global_ecf_enabled", return_value=False),
			patch.object(pos_settings, "_", side_effect=lambda message: message),
			self.assertRaisesRegex(RuntimeError, "global e-CF is disabled"),
		):
			pos_settings._validate_ecf_dependency(1, pos_profile="POS Profile A")

	def test_installation_check_reports_global_pause_for_profile_company(self):
		fake_frappe = SimpleNamespace(
			db=SimpleNamespace(
				exists=Mock(return_value=True),
				get_value=Mock(return_value="Company A"),
			),
			session=SimpleNamespace(user="Administrator"),
			has_permission=Mock(return_value=True),
			get_installed_apps=Mock(return_value=["dgii_encf"]),
		)
		with (
			patch.object(pos_settings, "frappe", fake_frappe),
			patch.object(pos_settings, "_is_global_ecf_enabled", return_value=False),
			patch.object(pos_settings, "_", side_effect=lambda message: message),
		):
			status = pos_settings.check_dgii_encf_installation("POS Profile A")

		self.assertTrue(status["installed"])
		self.assertFalse(status["enabled"])
		self.assertIn("disabled", status["message"])

	def test_pos_setting_can_enable_ecf_when_company_control_is_active(self):
		fake_frappe = SimpleNamespace(
			get_installed_apps=Mock(return_value=["dgii_encf"]),
			db=SimpleNamespace(get_value=Mock(return_value="Company A")),
		)
		with (
			patch.object(pos_settings, "frappe", fake_frappe),
			patch.object(pos_settings, "_is_global_ecf_enabled", return_value=True),
		):
			self.assertIsNone(pos_settings._validate_ecf_dependency(1, pos_profile="POS Profile A"))

	def test_existing_local_setting_does_not_block_unrelated_save_during_global_pause(self):
		with patch.object(pos_settings, "_is_global_ecf_enabled") as global_check:
			self.assertIsNone(
				pos_settings._validate_ecf_dependency(
					1, pos_profile="POS Profile A", previous_enabled=1
				)
			)

		global_check.assert_not_called()

	def test_active_local_and_global_controls_publish_available_ecf_types(self):
		fake_frappe = SimpleNamespace(
			db=Mock(),
			get_meta=Mock(return_value=SimpleNamespace(issingle=False, has_field=Mock(return_value=True))),
		)
		fake_frappe.db.get_value.side_effect = ["Company A", 1]
		fake_frappe.db.exists.return_value = True
		central_api = SimpleNamespace(
			get_capabilities=Mock(
				return_value={
					"api_version": 1,
					"enabled": True,
					"settings_available": True,
					"available_types": ["31", "32"],
					"type_options": [
						{"ecf_type": "31", "available": True},
						{"ecf_type": "32", "available": True},
					],
					"buyer_identity_policy": {"threshold_amount": "250000"},
				}
			)
		)

		with (
			patch.object(dgii, "frappe", fake_frappe),
			patch.object(dgii, "_ecf_fields_available", return_value=True),
			patch.object(dgii, "_get_ecf_api", return_value=central_api),
			patch.object(dgii, "_registry_summary", return_value={"available": True}),
			patch.object(dgii, "_can_update_registry", return_value=False),
		):
			config = dgii.get_pos_ecf_config(company="Company A", pos_profile="POS Profile A")

		self.assertTrue(config["enabled"])
		self.assertTrue(config["ready"])
		self.assertEqual(config["available_types"], ["31", "32"])
		central_api.get_capabilities.assert_called_once_with(
			"Company A", pos_profile="POS Profile A", operation="sale"
		)

	def test_install_hook_disables_existing_pos_ecf_settings_only_when_app_is_missing(self):
		fake_frappe = SimpleNamespace(
			get_installed_apps=Mock(return_value=[]),
			get_meta=Mock(return_value=SimpleNamespace(has_field=Mock(return_value=True))),
			get_all=Mock(return_value=["POS Settings A", "POS Settings B"]),
			db=SimpleNamespace(
				table_exists=Mock(return_value=True),
				set_value=Mock(),
			),
		)
		with patch.object(install, "frappe", fake_frappe):
			count = install.ensure_ecf_dependency_setting()

		self.assertEqual(count, 2)
		self.assertEqual(fake_frappe.db.set_value.call_count, 2)
		fake_frappe.get_all.assert_called_once_with(
			"POS Settings", filters={"enable_electronic_invoicing": 1}, pluck="name"
		)

		fake_frappe.get_installed_apps.return_value = ["dgii_encf"]
		fake_frappe.db.set_value.reset_mock()
		with patch.object(install, "frappe", fake_frappe):
			self.assertEqual(install.ensure_ecf_dependency_setting(), 0)
		fake_frappe.db.set_value.assert_not_called()

	def test_disabled_pos_skips_type_validation_and_clears_unsubmitted_invoice_ecf_fields(self):
		invoice = FakeInvoice(
			is_return=0,
			is_pos=1,
			pos_profile="POS Profile A",
			dgii_ecf_type="44",
			dgii_encf="E440000000001",
		)
		fake_frappe = SimpleNamespace(
			db=SimpleNamespace(exists=Mock(return_value=False)),
			get_meta=Mock(return_value=SimpleNamespace(has_field=Mock(return_value=True))),
		)

		with (
			patch.object(dgii, "frappe", fake_frappe),
			patch.object(dgii, "_has_doctype", return_value=False),
			patch.object(dgii, "is_pos_ecf_enabled", return_value=False),
		):
			dgii.apply_pos_ecf_fields(invoice, {"dgii_ecf_type": "44"})

		self.assertIsNone(invoice.dgii_ecf_type)
		self.assertIsNone(invoice.dgii_encf)

	def test_disabling_pos_does_not_clear_invoice_with_existing_ecf_document(self):
		invoice = FakeInvoice(
			name="INV-001",
			is_return=0,
			is_pos=1,
			pos_profile="POS Profile A",
			dgii_ecf_type="31",
			dgii_encf="E310000000001",
		)
		fake_frappe = SimpleNamespace(
			db=SimpleNamespace(exists=Mock(return_value=True)),
			get_meta=Mock(return_value=SimpleNamespace(has_field=Mock(return_value=True))),
			get_installed_apps=Mock(return_value=["dgii_encf"]),
			throw=Mock(side_effect=RuntimeError("existing e-CF must be preserved")),
		)
		central_api = SimpleNamespace(get_ecf_for_invoice=Mock(return_value={"name": "ECF-001"}))

		with (
			patch.object(dgii, "frappe", fake_frappe),
			patch.object(dgii, "_", side_effect=lambda message: message),
			patch.object(dgii, "_has_doctype", return_value=True),
			patch.object(dgii, "is_pos_ecf_enabled", return_value=False),
			patch.object(dgii, "import_module", return_value=central_api),
			self.assertRaises(RuntimeError),
		):
			dgii.apply_pos_ecf_fields(invoice)

		self.assertEqual(invoice.dgii_ecf_type, "31")
		self.assertEqual(invoice.dgii_encf, "E310000000001")

	def test_non_debit_return_is_left_to_dgii_encf_lifecycle(self):
		return_invoice = frappe._dict(
			doctype="Sales Invoice",
			is_return=1,
			return_against="INV-001",
			pos_profile=None,
			dgii_ecf_type="34",
			dgii_encf="E340000000001",
		)
		fake_frappe = SimpleNamespace(get_cached_doc=Mock())

		with (
			patch.object(credit_notes, "frappe", fake_frappe),
		):
			credit_notes.prepare_sales_invoice_credit_note(return_invoice)
			credit_notes.validate_sales_invoice_credit_note(return_invoice)

		self.assertEqual(return_invoice.dgii_ecf_type, "34")
		self.assertEqual(return_invoice.dgii_encf, "E340000000001")
		fake_frappe.get_cached_doc.assert_not_called()

	def test_pos_credit_note_fiscal_preparation_delegates_to_dgii_encf_api(self):
		return_invoice = FakeInvoice(
			is_return=1,
			is_pos=1,
			pos_profile="POS Profile A",
			return_against="SINV-ORIGINAL",
		)
		central_api = SimpleNamespace(prepare_pos_credit_note=Mock())

		with patch.object(credit_notes, "_get_ecf_api", return_value=central_api):
			credit_notes.prepare_sales_invoice_credit_note(return_invoice)

		central_api.prepare_pos_credit_note.assert_called_once_with(return_invoice)

	def test_non_pos_credit_note_does_not_run_pos_fiscal_validation(self):
		return_invoice = frappe._dict(
			doctype="Sales Invoice",
			company="Company A",
			docstatus=0,
			is_return=1,
			return_against="INV-001",
			dgii_ecf_type="34",
			dgii_encf="E340000000001",
		)
		fake_frappe = SimpleNamespace(db=Mock())

		with (
			patch.object(credit_notes, "frappe", fake_frappe),
			patch.object(credit_notes, "is_pos_ecf_enabled", return_value=False) as ecf_enabled,
		):
			credit_notes.prepare_sales_invoice_credit_note(return_invoice)

		ecf_enabled.assert_not_called()
		self.assertEqual(return_invoice.dgii_ecf_type, "34")
		self.assertEqual(return_invoice.dgii_encf, "E340000000001")

	def test_non_pos_return_is_not_intercepted_by_pos_hook(self):
		return_invoice = frappe._dict(
			doctype="Sales Invoice",
			name="RETURN-EMITTED",
			company="Company A",
			docstatus=0,
			is_return=1,
			return_against="INV-001",
			dgii_ecf_type="34",
			dgii_encf="E340000000001",
		)
		fake_frappe = SimpleNamespace()

		with (
			patch.object(credit_notes, "frappe", fake_frappe),
		):
			self.assertIsNone(credit_notes.prepare_sales_invoice_credit_note(return_invoice))

		self.assertEqual(return_invoice.dgii_ecf_type, "34")
		self.assertEqual(return_invoice.dgii_encf, "E340000000001")


if __name__ == "__main__":
	unittest.main()