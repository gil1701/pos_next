import unittest
from unittest.mock import patch

from pos_next.api.sales_invoice_hooks import validate as validate_sales_invoice


class FakeInvoice:
	def __init__(self, *, ecf_type, is_pos=True):
		self.dgii_ecf_type = ecf_type
		self.is_pos = is_pos
		self.pos_profile = None
		self.taxes_and_charges = "ITBIS 18%"
		self.taxes = [{"rate": 18, "description": "ITBIS"}]
		self.total_taxes_and_charges = 0
		self.tax_calculations = 0

	def get(self, fieldname, default=None):
		return getattr(self, fieldname, default)

	def set(self, fieldname, value):
		setattr(self, fieldname, value)

	def calculate_taxes_and_totals(self):
		self.tax_calculations += 1
		self.total_taxes_and_charges = sum(tax.get("tax_amount", 0) for tax in self.taxes)


class TestEcf44TaxExemption(unittest.TestCase):
	def test_sales_invoice_validation_does_not_duplicate_central_ecf44_tax_logic(self):
		invoice = FakeInvoice(ecf_type="44")
		invoice.taxes[0]["tax_amount"] = 18
		invoice.total_taxes_and_charges = 18

		with (
			patch("pos_next.api.sales_invoice_hooks.validate_pos_invoice_shift"),
			patch("pos_next.api.sales_invoice_hooks.apply_tax_inclusive"),
			patch("pos_next.api.sales_invoice_hooks.apply_late_return_itbis_exclusion"),
			patch("pos_next.api.sales_invoice_hooks.auto_assign_loyalty_program_on_invoice"),
			patch("pos_next.api.sales_invoice_hooks.sync_return_loyalty_program"),
		):
			validate_sales_invoice(invoice)

		self.assertEqual(invoice.taxes_and_charges, "ITBIS 18%")
		self.assertEqual(invoice.taxes, [{"rate": 18, "description": "ITBIS", "tax_amount": 18}])
		self.assertEqual(invoice.total_taxes_and_charges, 18)
		self.assertEqual(invoice.tax_calculations, 0)


if __name__ == "__main__":
	unittest.main()