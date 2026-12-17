# Copyright (c) 2026, BrainWise and contributors
# For license information, please see license.txt

"""Tests for POS invoice and return shift validation."""

import unittest
from unittest.mock import patch

import frappe

from pos_next.api.sales_invoice_hooks import _is_accounting_only_pos_return, validate_pos_invoice_shift


class TestSalesInvoiceShiftValidation(unittest.TestCase):
	def _accounting_return(self, payments=None):
		return frappe._dict(
			{
				"is_pos": 1,
				"is_return": 1,
				"is_debit_note": 0,
				"return_against": "POS-SINV-ORIGINAL",
				"company": "Test Company",
				"customer": "Test Customer",
				"payments": payments or [],
			}
		)

	def _submitted_pos_invoice(self):
		return frappe._dict(
			{
				"docstatus": 1,
				"is_pos": 1,
				"company": "Test Company",
				"customer": "Test Customer",
			}
		)

	def test_accounting_only_return_without_payment_does_not_require_shift(self):
		with patch(
			"pos_next.api.sales_invoice_hooks.frappe.db.get_value",
			return_value=self._submitted_pos_invoice(),
		):
			validate_pos_invoice_shift(self._accounting_return([frappe._dict(amount=0)]))

	def test_return_with_cash_refund_still_requires_shift(self):
		invoice = self._accounting_return([frappe._dict(amount=-100)])
		self.assertFalse(_is_accounting_only_pos_return(invoice))
		with patch(
			"pos_next.api.sales_invoice_hooks.frappe.db.get_value",
			return_value=self._submitted_pos_invoice(),
		):
			with self.assertRaises(frappe.ValidationError):
				validate_pos_invoice_shift(invoice)

	def test_cash_refund_with_matching_open_shift_is_allowed(self):
		invoice = self._accounting_return([frappe._dict(amount=-100)])
		invoice.update(pos_profile="POS-1", posa_pos_opening_shift="SHIFT-1")
		shift = frappe._dict(
			{
				"name": "SHIFT-1",
				"user": frappe.session.user,
				"status": "Open",
				"docstatus": 1,
				"pos_profile": "POS-1",
				"pos_closing_shift": None,
			}
		)
		with patch(
			"pos_next.api.sales_invoice_hooks.frappe.db.get_value",
			return_value=shift,
		):
			validate_pos_invoice_shift(invoice)

	def test_regular_pos_invoice_without_shift_still_requires_shift(self):
		invoice = frappe._dict(is_pos=1, is_return=0, payments=[])

		with self.assertRaises(frappe.ValidationError):
			validate_pos_invoice_shift(invoice)

	def test_debit_note_does_not_use_accounting_return_bypass(self):
		invoice = self._accounting_return()
		invoice.is_debit_note = 1

		with self.assertRaises(frappe.ValidationError):
			validate_pos_invoice_shift(invoice)

	def test_return_without_payment_requires_a_submitted_pos_source(self):
		for invalid_values in (
			{"docstatus": 0},
			{"is_pos": 0},
			{"company": "Another Company"},
			{"customer": "Another Customer"},
		):
			with self.subTest(invalid_values=invalid_values):
				invalid_source = self._submitted_pos_invoice()
				invalid_source.update(invalid_values)
				with patch(
					"pos_next.api.sales_invoice_hooks.frappe.db.get_value",
					return_value=invalid_source,
				):
					with self.assertRaises(frappe.ValidationError):
						validate_pos_invoice_shift(self._accounting_return())