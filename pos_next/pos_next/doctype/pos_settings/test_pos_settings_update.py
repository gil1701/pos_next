import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import erpnext
import frappe

from pos_next import install
from pos_next.pos_next.doctype.pos_settings import pos_settings


class FakeSettingsDocument:
	def __init__(self, database, values):
		self.database = database
		self.values = values.copy()
		self._original_modified = self.values["modified"]
		self.update_calls = []

	def update(self, values):
		self.update_calls.append(values.copy())
		self.values.update(values)

	def get(self, fieldname, default=None):
		return self.values.get(fieldname, default)

	def save(self):
		if self.database["modified"] != self._original_modified:
			raise frappe.TimestampMismatchError("Settings changed concurrently")

		self.database.update(
			{
				key: value
				for key, value in self.values.items()
				if key in {"allow_credit_sale", "allow_return", "pos_profile"}
			}
		)
		self.database["modified"] = "saved"
		self._original_modified = "saved"

	def reload(self):
		self.values = self.database.copy()
		self._original_modified = self.values["modified"]

	def as_dict(self):
		return self.values.copy()


class TestPOSSettingsUpdate(unittest.TestCase):
	def test_pos_settings_schema_preserves_erpnext_single_fields(self):
		repo_root = Path(__file__).resolve().parents[4]
		pos_next_schema = json.loads(
			(repo_root / "pos_next/pos_next/doctype/pos_settings/pos_settings.json").read_text()
		)
		erpnext_schema = json.loads(
			(Path(erpnext.__file__).resolve().parent / "accounts/doctype/pos_settings/pos_settings.json").read_text()
		)
		pos_next_fields = {field["fieldname"]: field for field in pos_next_schema["fields"]}
		erpnext_fields = {field["fieldname"]: field for field in erpnext_schema["fields"]}

		for fieldname in ("invoice_type", "post_change_gl_entries"):
			with self.subTest(fieldname=fieldname):
				self.assertIn(fieldname, pos_next_fields)
				self.assertIn(fieldname, pos_next_schema["field_order"])
				self.assertEqual(
					pos_next_fields[fieldname]["fieldtype"], erpnext_fields[fieldname]["fieldtype"]
				)
				self.assertEqual(
					pos_next_fields[fieldname].get("options"), erpnext_fields[fieldname].get("options")
				)
				self.assertEqual(
					pos_next_fields[fieldname].get("default"), erpnext_fields[fieldname].get("default")
				)

		self.assertEqual(pos_next_fields["invoice_type"].get("hidden", 0), 0)
		self.assertEqual(pos_next_fields["invoice_type"]["label"], "Invoice Type")
		self.assertLess(
			pos_next_schema["field_order"].index("invoice_type"),
			pos_next_schema["field_order"].index("barcode_tab"),
		)
		self.assertEqual(pos_next_fields["post_change_gl_entries"].get("hidden"), 1)

	def test_pos_settings_reclaim_preserves_profile_settings_table(self):
		fake_frappe = SimpleNamespace(
			db=SimpleNamespace(
				exists=Mock(return_value="POS Settings"),
				get_value=Mock(
					side_effect=[
						SimpleNamespace(module="Accounts", issingle=1),
						SimpleNamespace(module="POS Next", issingle=0),
					]
				),
				commit=Mock(),
				sql=Mock(),
			),
			reload_doc=Mock(),
			log_error=Mock(),
		)

		with (
			patch.object(install, "frappe", fake_frappe),
			patch.object(install, "log_message"),
		):
			install.reclaim_pos_settings_doctype(quiet=True)

		self.assertFalse(
			any("DROP TABLE" in call.args[0] for call in fake_frappe.db.sql.call_args_list)
		)
		self.assertEqual(
			fake_frappe.reload_doc.call_args_list[0].args,
			("pos_next", "doctype", "pos_settings"),
		)

	def test_pos_settings_reclaim_syncs_schema_when_already_owned(self):
		pos_next_meta = SimpleNamespace(module="POS Next", issingle=0)
		fake_frappe = SimpleNamespace(
			db=SimpleNamespace(
				exists=Mock(return_value="POS Settings"),
				get_value=Mock(side_effect=[pos_next_meta, pos_next_meta]),
				commit=Mock(),
				sql=Mock(),
			),
			reload_doc=Mock(),
			log_error=Mock(),
		)

		with (
			patch.object(install, "frappe", fake_frappe),
			patch.object(install, "log_message"),
		):
			install.reclaim_pos_settings_doctype(quiet=True)

		self.assertEqual(
			fake_frappe.reload_doc.call_args_list[0].args,
			("pos_next", "doctype", "pos_settings"),
		)
		self.assertTrue(fake_frappe.reload_doc.call_args_list[0].kwargs["force"])
		self.assertFalse(fake_frappe.db.sql.called)

	def test_pos_update_merges_changed_field_after_concurrent_desk_save(self):
		database = {
			"name": "settings-1",
			"doctype": "POS Settings",
			"modified": "before-desk-save",
			"allow_credit_sale": 0,
			"allow_return": 1,
			"pos_profile": "POSNEXT",
		}
		doc = FakeSettingsDocument(database, database)
		# Simulate a Desk save after the POS endpoint loaded its document.
		database["modified"] = "desk-save"
		database["allow_return"] = 1
		meta = SimpleNamespace(
			fields=[
				SimpleNamespace(fieldname="allow_credit_sale", fieldtype="Check"),
				SimpleNamespace(fieldname="allow_return", fieldtype="Check"),
				SimpleNamespace(fieldname="pos_profile", fieldtype="Link"),
			]
		)
		fake_frappe = SimpleNamespace(
			db=SimpleNamespace(exists=Mock(side_effect=[None, "settings-1"])),
			session=SimpleNamespace(user="Administrator"),
			has_permission=Mock(return_value=True),
			get_meta=Mock(return_value=meta),
			get_doc=Mock(return_value=doc),
			TimestampMismatchError=frappe.TimestampMismatchError,
		)

		with (
			patch.object(pos_settings, "frappe", fake_frappe),
		):
			result = pos_settings.update_pos_settings(
				"POSNEXT",
				{
					"allow_credit_sale": 1,
					"modified": "before-desk-save",
					"doctype": "POS Settings",
					"name": "settings-1",
					"owner": "Administrator",
					"pos_profile": "ANOTHER-PROFILE",
				},
			)

		self.assertEqual(database["allow_credit_sale"], 1)
		self.assertEqual(database["allow_return"], 1)
		self.assertEqual(database["pos_profile"], "POSNEXT")
		self.assertEqual(result["allow_credit_sale"], 1)
		self.assertEqual(result["allow_return"], 1)
		self.assertEqual([set(update) for update in doc.update_calls], [{"allow_credit_sale"}, {"allow_credit_sale"}])