import unittest

from pos_next.api.constants import DEFAULT_POS_SETTINGS, POS_SETTINGS_FIELDS


class TestSupplierPaymentSettings(unittest.TestCase):
	def test_supplier_payment_setting_is_in_pos_settings_responses(self):
		self.assertIn("allow_supplier_payments", POS_SETTINGS_FIELDS)

	def test_supplier_payments_default_to_disabled(self):
		self.assertEqual(DEFAULT_POS_SETTINGS["allow_supplier_payments"], 0)