"""Tests for POS adapters to the centralized e-CF capability API."""

import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from pos_next.api import dgii


class TestPosEcfTypes(unittest.TestCase):
	def test_sequence_availability_comes_from_dgii_encf_capabilities(self):
		api = SimpleNamespace(
			get_capabilities=Mock(return_value={"available_types": ["31", "32", "44", "45"]})
		)

		with patch.object(dgii, "_get_ecf_api", return_value=api):
			available = dgii._available_sequences("Test Company")
			debit_note_types = dgii._available_sequences("Test Company", {"33", "34"})

		self.assertEqual(available, {"31", "32", "44", "45"})
		self.assertEqual(debit_note_types, set())
		self.assertEqual(
			api.get_capabilities.call_args_list,
			[
				unittest.mock.call("Test Company", operation="sale"),
				unittest.mock.call("Test Company", operation="credit_note"),
			],
		)

	def test_buyer_identity_requirement_is_delegated_to_dgii_encf(self):
		api = SimpleNamespace(requires_buyer_tax_id=Mock(return_value=True))

		with patch.object(dgii, "_get_ecf_api", return_value=api):
			self.assertTrue(dgii._requires_tax_id("31", 100))

		api.requires_buyer_tax_id.assert_called_once_with("31", 100)

	def test_ecf_adapters_fail_closed_when_dgii_encf_is_unavailable(self):
		with patch.object(dgii, "_get_ecf_api", return_value=None):
			self.assertEqual(dgii._available_sequences("Test Company"), set())
			self.assertFalse(dgii._requires_tax_id("31", 100))


if __name__ == "__main__":
	unittest.main()