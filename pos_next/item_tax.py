# Copyright (c) 2026, BrainWise and contributors
# For license information, please see license.txt

from inspect import Parameter, signature

import frappe
from erpnext.stock import get_item_details
from frappe.utils import flt, nowdate


get_item_tax_template = get_item_details.get_item_tax_template
_get_item_tax_map = getattr(get_item_details, "_get_item_tax_map", None) or get_item_details.get_item_tax_map
_TAX_TEMPLATE_REQUIRES_OUT = signature(get_item_tax_template).parameters["out"].default is Parameter.empty
_TAX_MAP_USES_DOC = "doc" in signature(_get_item_tax_map).parameters


def _get_value(obj, key, default=None):
	if obj is None:
		return default
	if hasattr(obj, "get"):
		return obj.get(key, default)
	return getattr(obj, key, default)


def _set_value(obj, key, value):
	if isinstance(obj, dict):
		obj[key] = value
	else:
		setattr(obj, key, value)


def _has_field(obj, key):
	if isinstance(obj, dict):
		return key in obj
	return hasattr(obj, key)


def _uninitialized_invoice_rate(item, context):
	# Limit the rate fallback to apparently uninitialized, uncomplicated invoices.
	if not context.get("_fresh_invoice_rate_fallback"):
		return None
	if any(_get_value(item, field) for field in (
		"is_free_item", "pricing_rules", "discount_percentage", "discount_amount",
		"margin_type", "margin_rate_or_amount", "mapped_additional_discount_amount",
		"distributed_discount_amount",
	)):
		return None
	base_net_rate = _get_value(item, "base_net_rate")
	net_rate = _get_value(item, "net_rate")
	rate = _get_value(item, "rate")
	if (
		(base_net_rate is not None or net_rate is not None)
		and not flt(base_net_rate)
		and not flt(net_rate)
		and flt(rate)
	):
		return rate
	return None


def _base_net_rate(item, context):
	rate = _uninitialized_invoice_rate(item, context)
	if rate is not None:
		return flt(rate) * flt(_get_value(context, "conversion_rate") or 1)
	value = _get_value(item, "base_net_rate")
	if value is not None:
		return value
	for field in ("net_rate", "rate"):
		value = _get_value(item, field)
		if value is not None:
			return flt(value) * flt(_get_value(context, "conversion_rate") or 1)
	return None


def _transaction_net_rate(item, context):
	rate = _uninitialized_invoice_rate(item, context)
	if rate is not None:
		return rate
	value = _get_value(item, "net_rate")
	if value is not None:
		return value
	value = _get_value(item, "base_net_rate")
	if value is not None:
		return flt(value) / (flt(_get_value(context, "conversion_rate")) or 1)
	return _get_value(item, "rate")


def _tax_context(doc, pos_profile=None):
	company = _get_value(doc, "company") or _get_value(pos_profile, "company")
	tax_category = _get_value(doc, "tax_category")
	if tax_category is None:
		tax_category = _get_value(pos_profile, "tax_category")
	transaction_date = (
		_get_value(doc, "posting_date")
		or _get_value(doc, "transaction_date")
		or _get_value(pos_profile, "transaction_date")
		or nowdate()
	)

	context = frappe._dict(
		{
			"doctype": _get_value(doc, "doctype") or "Sales Invoice",
			"company": company,
			"tax_category": tax_category,
			"posting_date": transaction_date,
			"transaction_date": transaction_date,
			"taxes": _get_value(doc, "taxes") or [],
		}
	)
	is_new = getattr(doc, "is_new", None)
	context["_fresh_invoice_rate_fallback"] = bool(
		callable(is_new)
		and (is_new() or not _get_value(doc, "name"))
		and not any(_get_value(doc, field) for field in (
			"discount_amount", "additional_discount_percentage", "is_return", "is_consolidated",
		))
		and not any(flt(_get_value(tax, "included_in_print_rate")) for tax in context.taxes)
	)
	for field in ("currency", "conversion_rate", "selling_price_list", "price_list_currency", "plc_conversion_rate"):
		value = _get_value(doc, field)
		if value is None:
			value = _get_value(pos_profile, field)
		if value is not None:
			context[field] = value

	return context


def _item_tax_details(item, context):
	item_code = _get_value(item, "item_code")
	if not item_code:
		return {}

	args = frappe._dict(context)
	args.pop("_fresh_invoice_rate_fallback", None)
	args["item_code"] = item_code

	base_net_rate = _base_net_rate(item, context)
	if base_net_rate is not None:
		args["base_net_rate"] = base_net_rate
	net_rate = _transaction_net_rate(item, context)
	if net_rate is not None:
		args["net_rate"] = net_rate

	item_tax_template = _get_value(item, "item_tax_template")
	if item_tax_template:
		args["item_tax_template"] = item_tax_template

	item_doc = frappe.get_cached_doc("Item", item_code)
	item_doc.check_permission()
	if _TAX_TEMPLATE_REQUIRES_OUT:
		out = frappe._dict()
		selected_template = get_item_tax_template(args, item_doc, out) or out.get("item_tax_template")
	else:
		selected_template = get_item_tax_template(args, item_doc)
	if _TAX_MAP_USES_DOC:
		tax_rate = _get_item_tax_map(doc=context, tax_template=selected_template, as_json=True)
	else:
		tax_rate = _get_item_tax_map(context.company, selected_template, as_json=True)
	return {"item_tax_template": selected_template, "item_tax_rate": tax_rate}


def _cache_key(item, context):
	return (
		_get_value(item, "item_code"),
		_get_value(context, "company"),
		_get_value(context, "tax_category"),
		_get_value(context, "transaction_date"),
		_get_value(item, "item_tax_template"),
		_base_net_rate(item, context),
		_transaction_net_rate(item, context),
	)


def _apply_item_tax_details(item, details):
	if "item_tax_template" in details:
		_set_value(item, "item_tax_template", details.get("item_tax_template"))
	if "item_tax_rate" in details:
		_set_value(item, "item_tax_rate", details.get("item_tax_rate"))
	elif "item_tax_template" in details and not details.get("item_tax_template"):
		_set_value(item, "item_tax_rate", "{}")


def enrich_pos_items_with_tax_details(items, pos_profile_doc):
	"""Resolve POS item tax templates and rates through ERPNext's item-details logic."""
	if not items or not pos_profile_doc:
		return items

	context = _tax_context(None, pos_profile_doc)
	resolved = {}
	for item in items:
		if not _get_value(item, "item_code"):
			continue

		# Item-detail endpoints already include these fields from ERPNext.
		if _get_value(item, "item_tax_rate") is not None and _has_field(item, "item_tax_template"):
			continue

		key = _cache_key(item, context)
		if key not in resolved:
			resolved[key] = _item_tax_details(item, context)
		_apply_item_tax_details(item, resolved[key])

	return items


def apply_invoice_item_tax_details(invoice_doc, pos_profile_doc=None):
	"""Resolve item tax data before ERPNext calculates invoice taxes."""
	items = _get_value(invoice_doc, "items") or []
	if not items:
		return invoice_doc

	context = _tax_context(invoice_doc, pos_profile_doc)
	resolved = {}
	for item in items:
		if not _get_value(item, "item_code"):
			continue

		key = _cache_key(item, context)
		if key not in resolved:
			resolved[key] = _item_tax_details(item, context)
		_apply_item_tax_details(item, resolved[key])

	return invoice_doc