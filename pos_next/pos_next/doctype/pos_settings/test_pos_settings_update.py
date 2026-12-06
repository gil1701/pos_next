import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import frappe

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