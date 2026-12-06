"""Tests for POS e-CF type availability and taxpayer requirements."""

import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from pos_next.api.dgii import (
	ECF_TYPES,
	TAXPAYER_REQUIRED_ECF_TYPES,
	_requires_tax_id,
	_available_sequences,
)


class TestPosEcfTypes(unittest.TestCase):
	def test_pos_supports_consumer_credit_special_regime_and_governmental_types(self):
		self.assertEqual(ECF_TYPES, ("31", "32", "44", "45"))

	def test_special_regime_and_governmental_require_verified_taxpayer_ids(self):
		for ecf_type in TAXPAYER_REQUIRED_ECF_TYPES:
			with self.subTest(ecf_type=ecf_type):
				self.assertTrue(_requires_tax_id(ecf_type, 1))

		self.assertFalse(_requires_tax_id("32", 249999.99))
		self.assertTrue(_requires_tax_id("32", 250000))

	def test_available_sequences_include_special_regime_and_governmental(self):
		fake_frappe = Mock()
		fake_frappe.get_all.return_value = [
			SimpleNamespace(ecf_type=ecf_type, next_number=1, last_number=10, expiry_date=None)
			for ecf_type in ECF_TYPES
		]

		with (
			patch("pos_next.api.dgii.frappe", fake_frappe),
			patch("pos_next.api.dgii._has_doctype", return_value=True),
		):
			available = _available_sequences("Test Company")

		self.assertEqual(available, set(ECF_TYPES))
		self.assertEqual(
			fake_frappe.get_all.call_args.kwargs["filters"]["ecf_type"],
			["in", list(ECF_TYPES)],
		)


if __name__ == "__main__":
	unittest.main()