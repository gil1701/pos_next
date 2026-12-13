import json
import unittest
from pathlib import Path


APP_PATH = Path(__file__).resolve().parent


class TestNativePOSSettingsFields(unittest.TestCase):
	def test_pos_settings_retains_erpnext_native_fields(self):
		settings_path = APP_PATH / "pos_next" / "doctype" / "pos_settings" / "pos_settings.json"
		settings = json.loads(settings_path.read_text(encoding="utf-8"))
		fields = {field["fieldname"]: field for field in settings["fields"]}

		self.assertEqual(fields["invoice_fields"]["fieldtype"], "Table")
		self.assertEqual(fields["invoice_fields"]["options"], "POS Field")
		self.assertEqual(fields["invoice_fields"]["label"], "POS Additional Fields")
		self.assertEqual(fields["pos_search_fields"]["fieldtype"], "Table")
		self.assertEqual(fields["pos_search_fields"]["options"], "POS Search Fields")
		self.assertEqual(fields["pos_search_fields"]["label"], "POS Search Fields")
		self.assertIn("invoice_fields", settings["field_order"])
		self.assertIn("pos_search_fields", settings["field_order"])

	def test_reclaim_keeps_erpnext_singleton_values(self):
		install_source = (APP_PATH / "install.py").read_text(encoding="utf-8")
		reclaim_source = install_source.split("def reclaim_pos_settings_doctype", 1)[1]

		self.assertNotIn("DELETE FROM `tabSingles`", reclaim_source)


if __name__ == "__main__":
	unittest.main()