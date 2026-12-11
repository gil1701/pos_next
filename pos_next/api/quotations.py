# Copyright (c) 2026, BrainWise and contributors
# For license information, please see license.txt

"""POS endpoints for creating, browsing and invoicing ERPNext quotations."""

import json

import frappe
from frappe import _
from frappe.utils import add_days, cstr, flt, getdate, nowdate

from pos_next.api.sales_invoice_hooks import validate_pos_invoice_shift

ACTIVE_QUOTATION_STATUSES = ("Open", "Replied")
QUOTATION_INVOICE_MARKER = "[POS_NEXT_QUOTATION:{0}]"


def _parse_payload(data):
	if isinstance(data, str):
		data = json.loads(data) if data else {}
	if not isinstance(data, dict):
		frappe.throw(_("Invalid quotation data"))
	return data


def _get_accessible_profile(pos_profile):
	if not pos_profile:
		frappe.throw(_("POS Profile is required"))
	if frappe.session.user == "Guest":
		frappe.throw(_("You must be logged in to use quotations"))
	if not frappe.db.exists(
		"POS Profile User", {"parent": pos_profile, "user": frappe.session.user}
	):
		frappe.throw(_("You don't have access to this POS Profile"))

	profile = frappe.get_doc("POS Profile", pos_profile)
	if profile.disabled:
		frappe.throw(_("The POS Profile is disabled"))
	return profile


def _quotation_invoice_marker(quotation_name):
	return QUOTATION_INVOICE_MARKER.format(quotation_name)


def _normalize_items(items):
	if isinstance(items, str):
		items = json.loads(items) if items else []
	if not isinstance(items, list) or not items:
		frappe.throw(_("Add at least one item to the quotation"))

	normalized = []
	for item in items:
		if not isinstance(item, dict):
			frappe.throw(_("Invalid quotation item"))

		item_code = cstr(item.get("item_code")).strip()
		qty = flt(item.get("qty", item.get("quantity")))
		rate = flt(item.get("rate"))
		if not item_code or not frappe.db.exists("Item", item_code):
			frappe.throw(_("Invalid item in quotation"))
		if qty <= 0:
			frappe.throw(_("Item quantity must be greater than zero"))
		if rate < 0:
			frappe.throw(_("Item rate cannot be negative"))

		row = {
			"item_code": item_code,
			"qty": qty,
			"rate": rate,
			"price_list_rate": flt(item.get("price_list_rate", rate)),
			"discount_percentage": flt(item.get("discount_percentage")),
			"discount_amount": flt(item.get("discount_amount")),
			"is_rate_manually_edited": item.get("is_rate_manually_edited"),
			"original_rate": flt(item.get("original_rate")),
		}
		for fieldname in ("uom", "warehouse", "conversion_factor"):
			if item.get(fieldname):
				row[fieldname] = item[fieldname]
		normalized.append(row)

	return normalized


def _ensure_active_quotation(quotation, profile):
	if quotation.company != profile.company:
		frappe.throw(_("This quotation belongs to another company"))
	if quotation.quotation_to != "Customer":
		frappe.throw(_("Only customer quotations can be invoiced from POS"))
	if quotation.docstatus != 1 or quotation.status not in ACTIVE_QUOTATION_STATUSES:
		frappe.throw(_("This quotation is no longer available for invoicing"))
	if quotation.valid_till and getdate(quotation.valid_till) < getdate(nowdate()):
		frappe.throw(_("This quotation has expired"))

	profile_currency = profile.currency or frappe.db.get_value(
		"Company", profile.company, "default_currency"
	)
	if profile_currency and quotation.currency != profile_currency:
		frappe.throw(_("The quotation currency does not match the POS Profile currency"))


def _find_existing_invoice(quotation_name, company):
	marker = _quotation_invoice_marker(quotation_name)
	rows = frappe.get_all(
		"Sales Invoice",
		filters={
			"company": company,
			"docstatus": ["<", 2],
			"remarks": ["like", f"%{marker}%"],
		},
		fields=["name", "docstatus", "owner", "pos_profile", "posa_pos_opening_shift"],
		order_by="creation desc",
		limit_page_length=1,
	)
	return rows[0] if rows else None


@frappe.whitelist()
def get_quotations(pos_profile, search=None, limit=50, start=0):
	"""List submitted, unexpired customer quotations that are available in POS."""
	profile = _get_accessible_profile(pos_profile)
	limit = max(1, min(flt(limit) or 50, 100))
	start = max(0, flt(start) or 0)
	currency = profile.currency or frappe.db.get_value(
		"Company", profile.company, "default_currency"
	)

	conditions = [
		"q.company = %(company)s",
		"q.currency = %(currency)s",
		"q.quotation_to = 'Customer'",
		"q.docstatus = 1",
		"q.status IN ('Open', 'Replied')",
		"(q.valid_till IS NULL OR q.valid_till >= %(today)s)",
		"NOT EXISTS (SELECT 1 FROM `tabSales Invoice` si WHERE si.company = q.company "
		"AND si.docstatus < 2 AND LOCATE(CONCAT('[POS_NEXT_QUOTATION:', q.name, ']'), "
		"COALESCE(si.remarks, '')) > 0)",
	]
	params = {
		"company": profile.company,
		"currency": currency,
		"today": nowdate(),
		"limit": int(limit),
		"start": int(start),
	}
	if search:
		conditions.append(
			"(q.name LIKE %(search)s OR q.customer_name LIKE %(search)s OR q.party_name LIKE %(search)s)"
		)
		params["search"] = f"%{cstr(search).strip()}%"

	return frappe.db.sql(
		f"""
		SELECT q.name, q.transaction_date, q.creation, q.grand_total, q.currency,
			q.party_name AS customer, q.customer_name, q.valid_till, q.status
		FROM `tabQuotation` q
		WHERE {' AND '.join(conditions)}
		ORDER BY q.creation DESC
		LIMIT %(limit)s OFFSET %(start)s
		""",
		params,
		as_dict=True,
	)


@frappe.whitelist()
def get_quotation_detail(quotation_name, pos_profile):
	"""Return the permitted quotation header and its item rows for POS display."""
	profile = _get_accessible_profile(pos_profile)
	if not quotation_name or not frappe.db.exists("Quotation", quotation_name):
		frappe.throw(_("Quotation does not exist"))

	quotation = frappe.get_doc("Quotation", quotation_name)
	_ensure_active_quotation(quotation, profile)
	if _find_existing_invoice(quotation.name, profile.company):
		frappe.throw(_("This quotation already has a POS invoice in progress"))

	return {
		"name": quotation.name,
		"transaction_date": quotation.transaction_date,
		"creation": quotation.creation,
		"valid_till": quotation.valid_till,
		"customer": quotation.party_name,
		"customer_name": quotation.customer_name,
		"currency": quotation.currency,
		"status": quotation.status,
		"total": quotation.grand_total,
		"net_total": quotation.net_total,
		"taxes": [
			{"description": row.description, "rate": row.rate, "tax_amount": row.tax_amount}
			for row in quotation.get("taxes", [])
		],
		"items": [
			{
				"name": row.name,
				"item_code": row.item_code,
				"item_name": row.item_name,
				"description": row.description,
				"qty": row.qty,
				"uom": row.uom,
				"rate": row.rate,
				"amount": row.amount,
				"discount_percentage": row.discount_percentage,
				"discount_amount": row.discount_amount,
			}
			for row in quotation.get("items", [])
			if not row.get("is_alternative")
		],
	}


@frappe.whitelist()
def delete_quotation(quotation_name, pos_profile):
	"""Cancel an active customer quotation after validating POS access and links."""
	profile = _get_accessible_profile(pos_profile)
	if not quotation_name or not frappe.db.exists("Quotation", quotation_name):
		frappe.throw(_("Quotation does not exist"))

	frappe.db.get_value("Quotation", quotation_name, "name", for_update=True)
	quotation = frappe.get_doc("Quotation", quotation_name)
	if quotation.company != profile.company:
		frappe.throw(_("This quotation belongs to another company"))
	if quotation.quotation_to != "Customer":
		frappe.throw(_("Only customer quotations can be deleted from POS"))
	if quotation.docstatus != 1 or quotation.status not in ACTIVE_QUOTATION_STATUSES:
		frappe.throw(_("Only open or replied quotations can be deleted from POS"))
	if _find_existing_invoice(quotation.name, profile.company):
		frappe.throw(_("This quotation already has a POS invoice in progress"))

	quotation.flags.ignore_permissions = True
	quotation.cancel()
	return {"name": quotation.name, "status": quotation.status}


@frappe.whitelist()
def create_quotation(data):
	"""Create and submit a customer quotation from the active POS cart."""
	data = _parse_payload(data)
	profile = _get_accessible_profile(data.get("pos_profile"))
	customer = cstr(data.get("customer") or profile.get("customer")).strip()
	if not customer or not frappe.db.exists("Customer", customer):
		frappe.throw(_("Select a valid customer before creating a quotation"))

	quotation = frappe.new_doc("Quotation")
	quotation.quotation_to = "Customer"
	quotation.party_name = customer
	quotation.company = profile.company
	quotation.currency = profile.currency or frappe.db.get_value(
		"Company", profile.company, "default_currency"
	)
	quotation.selling_price_list = profile.selling_price_list
	quotation.transaction_date = nowdate()
	quotation.valid_till = add_days(nowdate(), 30)
	quotation.ignore_pricing_rule = 1
	if profile.get("taxes_and_charges"):
		quotation.taxes_and_charges = profile.taxes_and_charges

	from pos_next.api.invoices import validate_manual_rate_edit

	pos_settings = frappe.db.get_value(
		"POS Settings",
		{"pos_profile": profile.name},
		["allow_user_to_edit_rate", "max_discount_allowed"],
		as_dict=True,
	)
	quotation_items = _normalize_items(data.get("items"))
	for item in quotation_items:
		validation = validate_manual_rate_edit(item, profile.name, pos_settings)
		if not validation.get("valid"):
			frappe.throw(validation.get("message"))
		item.pop("is_rate_manually_edited", None)
		item.pop("original_rate", None)
		quotation.append("items", item)

	additional_discount = flt(data.get("additional_discount"))
	if additional_discount > 0:
		quotation.apply_discount_on = "Net Total"
		quotation.discount_amount = additional_discount

	quotation.flags.ignore_permissions = True
	quotation.run_method("set_missing_values")
	for row, item in zip(quotation.get("items", []), quotation_items):
		row.rate = item["rate"]
		row.price_list_rate = item["price_list_rate"]
		row.discount_percentage = item["discount_percentage"]
		row.discount_amount = item["discount_amount"]
	quotation.run_method("calculate_taxes_and_totals")
	quotation.insert(ignore_permissions=True)
	quotation.submit()

	return {
		"name": quotation.name,
		"transaction_date": quotation.transaction_date,
		"creation": quotation.creation,
		"customer": quotation.party_name,
		"customer_name": quotation.customer_name,
		"currency": quotation.currency,
		"total": quotation.grand_total,
		"status": quotation.status,
	}


@frappe.whitelist()
def prepare_quotation_invoice(quotation_name, pos_profile, pos_opening_shift):
	"""Create a POS Sales Invoice draft using ERPNext's Quotation mapper."""
	profile = _get_accessible_profile(pos_profile)
	if not quotation_name or not frappe.db.exists("Quotation", quotation_name):
		frappe.throw(_("Quotation does not exist"))

	frappe.db.get_value("Quotation", quotation_name, "name", for_update=True)
	quotation = frappe.get_doc("Quotation", quotation_name)
	_ensure_active_quotation(quotation, profile)

	existing = _find_existing_invoice(quotation.name, profile.company)
	if existing:
		if (
			int(existing.docstatus) == 0
			and existing.owner == frappe.session.user
			and existing.pos_profile == profile.name
			and existing.posa_pos_opening_shift == pos_opening_shift
		):
			return frappe.get_doc("Sales Invoice", existing.name).as_dict()
		frappe.throw(_("This quotation already has a POS invoice in progress"))

	shift_context = frappe._dict(
		{
			"is_pos": 1,
			"pos_profile": profile.name,
			"posa_pos_opening_shift": pos_opening_shift,
		}
	)
	validate_pos_invoice_shift(shift_context)

	from erpnext.selling.doctype.quotation.quotation import (
		_make_sales_invoice,
		validate_quotation_expiry,
	)

	validate_quotation_expiry(quotation.name)
	invoice = _make_sales_invoice(quotation.name, ignore_permissions=True)
	invoice.pos_profile = profile.name
	invoice.is_pos = 1
	invoice.update_stock = 1
	invoice.posa_pos_opening_shift = pos_opening_shift
	invoice.company = profile.company
	marker = _quotation_invoice_marker(quotation.name)
	remarks = cstr(invoice.get("remarks")).strip()
	invoice.remarks = f"{marker}\n{remarks}" if remarks else marker
	invoice.flags.ignore_permissions = True
	validate_pos_invoice_shift(invoice)
	invoice.insert(ignore_permissions=True)

	return invoice.as_dict()