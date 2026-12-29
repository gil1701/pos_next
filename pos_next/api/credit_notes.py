"""POS integration for DGII electronic credit and debit notes."""

from decimal import Decimal, InvalidOperation

import frappe
from frappe import _
from frappe.utils import cint, cstr

from pos_next.api.dgii import _get_ecf_api


CREDIT_NOTE_ECF_TYPE = "34"
DEBIT_NOTE_ECF_TYPE = "33"


def is_pos_ecf_enabled(pos_profile=None, company=None):
	"""Resolve POS e-CF settings only when the credit-note hook needs them."""
	from pos_next.api.dgii import is_pos_ecf_enabled as check_ecf_enabled

	return check_ecf_enabled(pos_profile, company=company)


def _is_empty_reference_quantity(value):
	if value in (None, ""):
		return True
	try:
		return Decimal(str(value).strip()) == 0
	except (InvalidOperation, TypeError, ValueError):
		return False


def _set_credit_note_invoice_fields(doc, original_ecf):
	"""Delegate fiscal note fields to dgii_encf and retain POS item cleanup."""
	api = _get_ecf_api()
	if not api:
		frappe.throw(_("Install and migrate dgii_encf before preparing an electronic credit note."))
	api.prepare_pos_credit_note(doc)

	for item in doc.get("items") or []:
		if not cstr(item.get("dgii_reference_unit") or "").strip() and _is_empty_reference_quantity(
			item.get("dgii_reference_quantity")
		):
			item.dgii_reference_quantity = None


def _is_pos_debit_note(doc):
	flags = getattr(doc, "flags", {}) or {}
	return bool(
		doc.doctype == "Sales Invoice"
		and cint(doc.get("is_debit_note"))
		and not cint(doc.get("is_return"))
		and flags.get("pos_next_ecf_debit_note")
	)


def _get_pos_debit_note_context(doc, profile=None):
	profile = profile or doc.get("pos_profile")
	company = doc.get("company")
	if not profile:
		frappe.throw(_("A POS Profile is required to create an e-CF 33 debit note."))
	profile_company = frappe.db.get_value("POS Profile", profile, "company")
	if profile_company != company:
		frappe.throw(_("The POS Profile must belong to the debit note company."))
	api = _get_ecf_api()
	if not api:
		frappe.throw(_("Install and migrate dgii_encf before issuing an electronic debit note."))

	source_name = doc.get("return_against")
	if not source_name:
		frappe.throw(_("Select the original invoice for this electronic debit note."))
	original, original_ecf = api.get_note_source_context(
		source_name, company, doc.get("customer"), DEBIT_NOTE_ECF_TYPE
	)

	flags = getattr(doc, "flags", None)
	if flags is not None:
		flags.pos_next_ecf_debit_note_profile = profile
	return original, original_ecf


def _set_debit_note_invoice_fields(doc, original_ecf):
	api = _get_ecf_api()
	if not api:
		frappe.throw(_("Install and migrate dgii_encf before preparing an electronic debit note."))
	api.prepare_pos_debit_note(doc, doc.get("pos_profile"))
	reason = cstr(doc.get("dgii_modification_reason") or doc.get("remarks") or "").strip()
	if reason:
		doc.dgii_modification_reason = reason


def _ecf_app_available():
	return bool(_get_ecf_api() and frappe.get_meta("Sales Invoice").has_field("dgii_ecf_type"))


def _get_invoice_ecf_document(invoice_name):
	api = _get_ecf_api()
	return api.get_ecf_for_invoice(invoice_name) if api else None


def _credit_note_requires_buyer_identity(original, original_ecf):
	api = _get_ecf_api()
	if not api:
		return True
	total = original_ecf.get("grand_total") if cstr(original_ecf.get("currency") or "DOP").upper() == "DOP" else original.get("base_grand_total")
	return bool(api.requires_buyer_tax_id(original_ecf.get("ecf_type"), total))


def prepare_sales_invoice_credit_note(doc, method=None):
	"""Delegate POS return fiscal data to the central e-CF application API."""
	if doc.doctype != "Sales Invoice":
		return
	if _is_pos_debit_note(doc):
		prepare_sales_invoice_debit_note(doc)
		return
	if not doc.get("is_return") or not (doc.get("is_pos") or doc.get("pos_profile")):
		return
	api = _get_ecf_api()
	if not api:
		if doc.get("dgii_ecf_type"):
			frappe.throw(_("Install and migrate dgii_encf before preparing an electronic credit note."))
		return
	api.prepare_pos_credit_note(doc)


def validate_sales_invoice_credit_note(doc, method=None):
	"""Delegate the POS debit-note case; dgii_encf validates e-CF 33/34 generally."""
	if doc.doctype != "Sales Invoice":
		return
	if _is_pos_debit_note(doc):
		validate_sales_invoice_debit_note(doc)


def prepare_sales_invoice_debit_note(doc, method=None):
	"""Prepare a POS debit note as a native, non-stock Sales Invoice."""
	if not _is_pos_debit_note(doc):
		return
	profile = doc.get("pos_profile")
	reason = cstr(doc.get("dgii_modification_reason") or doc.get("remarks") or "").strip()
	api = _get_ecf_api()
	if not api:
		frappe.throw(_("Install and migrate dgii_encf before preparing an electronic debit note."))
	api.prepare_pos_debit_note_draft(doc, profile)
	doc.dgii_modification_reason = reason or None
	if getattr(getattr(doc, "meta", None), "has_field", lambda fieldname: False)(
		"posa_pos_opening_shift"
	):
		doc.posa_pos_opening_shift = None
	if doc.flags:
		doc.flags.pos_next_ecf_debit_note_profile = profile


def validate_sales_invoice_debit_note(doc, method=None):
	"""Revalidate the POS profile, original e-CF, and type-33 sequence before submit."""
	profile = getattr(doc, "flags", {}).get("pos_next_ecf_debit_note_profile")
	if not is_pos_ecf_enabled(profile, company=doc.get("company")):
		frappe.throw(_("Electronic invoicing must be enabled for this POS Profile and company."))
	api = _get_ecf_api()
	if not api:
		frappe.throw(_("Install and migrate dgii_encf before submitting an electronic debit note."))
	api.validate_pos_debit_note(doc, profile)


def prepare_ecf_credit_note_document(doc, method=None):
	"""Compatibility adapter to the centralized dgii_encf note-preparation API."""
	api = _get_ecf_api()
	if api:
		return api.prepare_ecf_note_document(doc, method)


def get_credit_note_print_data(invoice_name):
	"""Return note 34 data for existing local receipt consumers."""
	return get_ecf_note_print_data(invoice_name, CREDIT_NOTE_ECF_TYPE)


def get_debit_note_print_data(invoice_name):
	"""Return note 33 data from its ECF Document for local receipt consumers."""
	return get_ecf_note_print_data(invoice_name, DEBIT_NOTE_ECF_TYPE)


def get_ecf_note_print_data(invoice_name, ecf_type=None):
	"""Return note status and original e-CF reference from ECF Document."""
	api = _get_ecf_api()
	return api.get_note_print_data(invoice_name, ecf_type) if api else {}


def _assert_pos_profile_access(pos_profile):
	has_profile_access = frappe.db.exists(
		"POS Profile User", {"parent": pos_profile, "user": frappe.session.user}
	)
	if not has_profile_access and not frappe.has_permission("Sales Invoice", "read"):
		frappe.throw(_("You do not have access to this POS Profile."), frappe.PermissionError)


def _copy_child_rows(rows):
	identity_fields = {
		"name",
		"parent",
		"parentfield",
		"parenttype",
		"idx",
		"docstatus",
		"creation",
		"modified",
		"owner",
		"modified_by",
	}
	return [
		frappe._dict(
			{
				fieldname: value
				for fieldname, value in (row.as_dict() if hasattr(row, "as_dict") else row).items()
				if fieldname not in identity_fields
			}
		)
		for row in rows or []
	]


@frappe.whitelist()
def get_pos_debit_note_sources(pos_profile, search=None, limit=20, start=0):
	"""List submitted source invoices that have an associated sales e-CF."""
	if not pos_profile:
		frappe.throw(_("POS Profile is required."))
	_assert_pos_profile_access(pos_profile)
	company = frappe.db.get_value("POS Profile", pos_profile, "company")
	if not company or not is_pos_ecf_enabled(pos_profile, company=company):
		frappe.throw(_("Electronic invoicing must be enabled for this POS Profile and company."))
	api = _get_ecf_api()
	if not api:
		frappe.throw(_("Install and migrate dgii_encf before creating an electronic debit note."))
	capabilities = api.get_capabilities(company, pos_profile=pos_profile, operation="debit_note")
	if DEBIT_NOTE_ECF_TYPE not in capabilities.get("available_types", []):
		frappe.throw(_("No active DGII sequence is available for electronic debit notes (e-CF 33)."))
	return api.get_note_source_invoices(company, search, limit, start, pos_profile)


@frappe.whitelist()
def prepare_pos_debit_note(invoice_name, pos_profile):
	"""Prepare positive, non-stock item lines for a native POS debit note."""
	if not invoice_name or not pos_profile:
		frappe.throw(_("An original invoice and POS Profile are required."))
	_assert_pos_profile_access(pos_profile)
	original = frappe.get_cached_doc("Sales Invoice", invoice_name)
	context = frappe._dict(
		{
			"company": original.company,
			"customer": original.customer,
			"return_against": original.name,
			"pos_profile": pos_profile,
		}
	)
	original, original_ecf = _get_pos_debit_note_context(context, pos_profile)

	copy_fields = (
		"company",
		"customer",
		"customer_name",
		"tax_id",
		"currency",
		"conversion_rate",
		"selling_price_list",
		"price_list_currency",
		"plc_conversion_rate",
		"cost_center",
		"territory",
		"project",
		"branch",
		"taxes_and_charges",
		"additional_discount_percentage",
		"discount_amount",
		"apply_discount_on",
		"discount_account",
	)
	debit_note = frappe._dict({"doctype": "Sales Invoice"})
	for fieldname in copy_fields:
		value = original.get(fieldname)
		if value is not None:
			debit_note[fieldname] = value
	debit_note.items = _copy_child_rows(original.get("items"))
	debit_note.taxes = _copy_child_rows(original.get("taxes"))
	debit_note.sales_team = _copy_child_rows(original.get("sales_team"))
	api = _get_ecf_api()
	if not api:
		frappe.throw(_("Install and migrate dgii_encf before preparing an electronic debit note."))
	api.prepare_pos_debit_note_draft(debit_note, pos_profile)
	debit_note.dgii_modification_reason = ""
	debit_note.remarks = ""
	debit_note._original_invoice = {
		"name": original.name,
		"customer": original.customer,
		"customer_name": original.customer_name,
		"posting_date": original.posting_date,
		"grand_total": original.grand_total,
		"ecf_type": original_ecf.ecf_type,
		"encf": original_ecf.encf,
		"dgii_status": original_ecf.dgii_status,
	}
	return debit_note


@frappe.whitelist()
def get_pos_credit_notes(pos_profile, search=None, limit=20, start=0):
	"""List all submitted e-CF 34 notes for an authorized POS Profile."""
	if not pos_profile:
		frappe.throw(_("POS Profile is required."))
	_assert_pos_profile_access(pos_profile)
	api = _get_ecf_api()
	return api.get_pos_credit_notes(pos_profile, search, limit, start) if api else {
		"credit_notes": [], "total_count": 0
	}