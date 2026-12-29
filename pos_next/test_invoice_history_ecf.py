import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import frappe

from pos_next.api.dgii import get_pos_invoice_ecf_numbers
from pos_next.api.invoices import _add_ecf_numbers_to_invoice_history


POS_APP_ROOT = Path(__file__).resolve().parents[1]


class TestInvoiceHistoryEcf(unittest.TestCase):
	def test_pos_adapter_requests_ecf_numbers_from_central_api_in_one_batch(self):
		api = SimpleNamespace(get_sales_invoice_ecf_numbers=Mock(return_value={"INV-1": "E310000000001"}))
		invoice_names = ["INV-1", "INV-2"]

		with patch("pos_next.api.dgii._get_ecf_api", return_value=api):
			result = get_pos_invoice_ecf_numbers(invoice_names, pos_profile="POS-TEST")

		self.assertEqual(result, {"INV-1": "E310000000001"})
		api.get_sales_invoice_ecf_numbers.assert_called_once_with(
			invoice_names, pos_profile="POS-TEST"
		)

	def test_history_rows_keep_internal_name_and_receive_available_ecf_number(self):
		invoice = frappe._dict(name="ACC-SINV-2026-00012")

		with patch(
			"pos_next.api.dgii.get_pos_invoice_ecf_numbers",
			return_value={invoice.name: "E310000000012"},
		) as lookup:
			_add_ecf_numbers_to_invoice_history([invoice], "POS-TEST")

		self.assertEqual(invoice.name, "ACC-SINV-2026-00012")
		self.assertEqual(invoice.encf, "E310000000012")
		lookup.assert_called_once_with([invoice.name], pos_profile="POS-TEST")

	def test_history_rows_have_no_ecf_number_when_central_api_has_none(self):
		invoice = frappe._dict(name="ACC-SINV-2026-00013")

		with patch("pos_next.api.dgii.get_pos_invoice_ecf_numbers", return_value={}):
			_add_ecf_numbers_to_invoice_history([invoice], "POS-TEST")

		self.assertIsNone(invoice.encf)

	def test_history_template_displays_ecf_only_when_present(self):
		template = (
			POS_APP_ROOT / "POS" / "src" / "components" / "sale" / "InvoiceHistoryDialog.vue"
		).read_text(encoding="utf-8")

		self.assertIn('v-if="invoice.encf"', template)
		self.assertIn('{{ __("e-NCF") }}: {{ invoice.encf }}', template)
		self.assertIn("{{ invoice.name }}", template)


if __name__ == "__main__":
	unittest.main()