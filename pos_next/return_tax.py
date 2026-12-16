"""Tax handling for Dominican Republic sales returns."""

import json
from collections import defaultdict
from datetime import date, datetime

import frappe
from frappe.utils import flt, getdate


ITBIS_RETURN_DAYS = 30
DOMINICAN_COUNTRIES = {"Dominican Republic", "República Dominicana"}


def is_itbis_tax_row(tax):
	"""Identify the Dominican ITBIS row from its configured account or description."""
	return any(
		"itbis" in str(tax.get(fieldname) or "").casefold()
		for fieldname in ("account_head", "description")
	)


def can_refund_itbis(return_date, original_date):
	"""ITBIS may be reversed through 30 days after the fiscal issue date."""
	try:
		from dgii_encf.dgii_encf.doctype.ecf_document.credit_note_dates import (
			can_refund_itbis as _can_refund_itbis,
		)
	except ImportError:
		if return_date in (None, "") or original_date in (None, ""):
			raise ValueError("La fecha de emisión y la fecha del e-CF modificado son obligatorias.")
		if isinstance(return_date, datetime):
			return_date = return_date.date()
		elif not isinstance(return_date, date):
			return_date = getdate(return_date)
		if isinstance(original_date, datetime):
			original_date = original_date.date()
		elif not isinstance(original_date, date):
			original_date = getdate(original_date)
		elapsed_days = (return_date - original_date).days
		if elapsed_days < 0:
			raise ValueError("La fecha del e-CF modificado no puede ser posterior a la fecha de emisión.")
		return elapsed_days <= ITBIS_RETURN_DAYS

	return _can_refund_itbis(return_date, original_date)


def _original_ecf_issue_date(original):
	"""Use the original e-CF's issue date when available, matching its XML reference."""
	if not original.get("name"):
		return original.get("posting_date")

	db_exists = getattr(frappe.db, "exists", None)
	if not callable(db_exists) or not db_exists("DocType", "ECF Document"):
		return original.get("posting_date")

	rows = frappe.get_all(
		"ECF Document",
		filters={"sales_invoice": original.name},
		fields=["issue_date"],
		order_by="creation desc",
		limit_page_length=1,
	)
	return rows[0].get("issue_date") if rows else original.get("posting_date")


def _parse_tax_detail(value):
	if not value:
		return {}
	if isinstance(value, str):
		return json.loads(value)
	return value


def _line_key(item):
	return item.get("sales_invoice_item") or item.get("name") or item.get("item_code")


def _item_tax_rates(item):
	try:
		return _parse_tax_detail(item.get("item_tax_rate"))
	except (json.JSONDecodeError, TypeError, ValueError):
		return {}


def _line_weight(item, tax_rate=0):
	base = abs(flt(item.get("net_amount") or item.get("amount")))
	if not base:
		base = abs(flt(item.get("net_rate") or item.get("rate"))) * abs(flt(item.get("qty")))
	return base * (abs(flt(tax_rate)) or 1)


def _allocate_tax_amount(result, entries, amount, weight_for_entry, precision):
	amount = abs(flt(amount))
	if not amount or not entries:
		return
	weights = [max(0, flt(weight_for_entry(entry))) for entry in entries]
	weight_total = sum(weights)
	if not weight_total:
		weights = [abs(flt(entry.get("qty"))) or 1 for entry in entries]
		weight_total = sum(weights)

	allocated = 0
	for index, (entry, weight) in enumerate(zip(entries, weights, strict=True)):
		key = _line_key(entry)
		if not key:
			continue
		share = (
			round(amount - allocated, precision)
			if index == len(entries) - 1
			else round(amount * weight / weight_total, precision)
		)
		result[key] += share
		allocated += share


def build_item_tax_map(taxes, items=None, precision=2):
	"""Return absolute tax amounts by source item-row id, including non-itemized taxes.

	ERPNext tax rows do not always contain ``item_wise_tax_detail``. When it is absent,
	allocate the saved row total only to items whose saved ``item_tax_rate`` names that
	tax account, weighted by each line's discounted net amount and applied rate.
	"""
	result = defaultdict(float)
	items = list(items or [])
	items_by_code = defaultdict(list)
	for item in items:
		if item.get("item_code"):
			items_by_code[str(item.get("item_code"))].append(item)

	for tax in taxes or []:
		try:
			details = _parse_tax_detail(tax.get("item_wise_tax_detail"))
		except (json.JSONDecodeError, TypeError, ValueError):
			details = {}

		if details:
			for item_code, detail in details.items():
				entries = items_by_code.get(str(item_code), [])
				if not entries:
					result[str(item_code)] += abs(flt(detail[1] if isinstance(detail, (list, tuple)) else detail))
					continue
				tax_amount = detail[1] if isinstance(detail, (list, tuple)) else detail
				tax_rate = detail[0] if isinstance(detail, (list, tuple)) and detail else 0
				_allocate_tax_amount(
					result,
					entries,
					tax_amount,
					lambda item: _line_weight(item, tax_rate),
					precision,
				)
			continue

		account_head = str(tax.get("account_head") or "").casefold()
		if not account_head:
			continue
		entries_with_rates = []
		for item in items:
			rates = _item_tax_rates(item)
			matched_rate = next(
				(flt(rate) for account, rate in rates.items() if str(account).casefold() == account_head),
				None,
			)
			if matched_rate is not None and matched_rate != 0:
				entries_with_rates.append((item, matched_rate))
		if not entries_with_rates:
			continue

		tax_amount = tax.get("tax_amount_after_discount_amount")
		if tax_amount in (None, "") or not flt(tax_amount):
			tax_amount = tax.get("tax_amount") or tax.get("base_tax_amount")
		_allocate_tax_amount(
			result,
			[entry for entry, _ in entries_with_rates],
			tax_amount,
			lambda item: _line_weight(
				item,
				next(rate for candidate, rate in entries_with_rates if candidate is item),
			),
			precision,
		)

	return dict(result)


def apply_late_return_itbis_exclusion(invoice):
	"""For a Dominican return after 30 days, retain the price but not the ITBIS credit."""
	if not invoice.get("is_return") or not invoice.get("return_against") or not invoice.get("company"):
		return False

	country = frappe.db.get_value("Company", invoice.company, "country")
	if country not in DOMINICAN_COUNTRIES:
		return False

	original = frappe.get_cached_doc("Sales Invoice", invoice.return_against)
	try:
		refund_itbis = can_refund_itbis(invoice.get("posting_date"), _original_ecf_issue_date(original))
	except ValueError as error:
		frappe.throw(str(error), frappe.ValidationError)
	if refund_itbis:
		return False

	original_taxes = list(original.get("taxes") or [])
	itbis_taxes = [tax for tax in original_taxes if is_itbis_tax_row(tax)]
	if not itbis_taxes:
		return False

	original_items = list(original.get("items") or [])
	itbis_amounts = build_item_tax_map(itbis_taxes, original_items)
	items_by_name = {item.get("name"): item for item in original_items if item.get("name")}
	items_by_code = defaultdict(list)
	for item in original_items:
		if item.get("item_code"):
			items_by_code[str(item.get("item_code"))].append(item)
	itbis_included = any(tax.get("included_in_print_rate") for tax in itbis_taxes)

	for item in invoice.get("items") or []:
		original_item = items_by_name.get(item.get("sales_invoice_item"))
		if not original_item:
			matches = items_by_code.get(str(item.get("item_code")), [])
			if len(matches) == 1:
				original_item = matches[0]
		if not original_item:
			frappe.throw(
				frappe._("A returned item must reference its original invoice row to exclude ITBIS after 30 days.")
			)

		original_qty = abs(flt(original_item.get("qty"))) or 1
		itbis_per_unit = itbis_amounts.get(original_item.get("name"), 0) / original_qty
		if itbis_included:
			refund_rate = max(0, flt(original_item.get("rate")) - itbis_per_unit)
		else:
			refund_rate = flt(original_item.get("net_rate") or original_item.get("rate"))
		item.rate = refund_rate
		item.price_list_rate = refund_rate
		item.discount_percentage = 0
		item.discount_amount = 0

	invoice.set("taxes", [tax for tax in invoice.get("taxes") or [] if not is_itbis_tax_row(tax)])
	invoice.taxes_and_charges = None
	invoice.calculate_taxes_and_totals()
	return True