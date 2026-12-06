"""POS integration for DGII electronic credit notes (e-CF type 34)."""

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

import frappe
from frappe import _
from frappe.utils import cint, cstr, flt

from pos_next.api.dgii import _available_sequences, _has_doctype
from pos_next.dgii_registry import normalize_tax_id


CREDIT_NOTE_ECF_TYPE = "34"
SUPPORTED_SOURCE_ECF_TYPES = {"31", "32", "44", "45"}
ACCEPTED_DGII_STATUSES = {"Aceptado", "Aceptado condicional"}
MODIFICATION_CODE_AMOUNT = "3 - Corrige los montos del NCF modificado"
MODIFICATION_CODE_FULL_ANNULMENT = "1 - Anula el NCF modificado (anulación total)"
DEFAULT_MODIFICATION_REASON = "Devolución de productos POS"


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
	"""Set DGII note fields before Sales Invoice validation and normalize empty optional data."""
	return_total = abs(Decimal(str(doc.get("grand_total") or 0))).quantize(
		Decimal("0.01"), rounding=ROUND_HALF_UP
	)
	original_total = abs(Decimal(str(original_ecf.get("grand_total") or 0))).quantize(
		Decimal("0.01"), rounding=ROUND_HALF_UP
	)
	doc.dgii_modification_code = (
		MODIFICATION_CODE_FULL_ANNULMENT
		if abs(return_total - original_total) <= Decimal("0.01")
		else MODIFICATION_CODE_AMOUNT
	)
	reason = (
		doc.get("remarks")
		or doc.get("dgii_modification_reason")
		or DEFAULT_MODIFICATION_REASON
	)
	doc.dgii_modification_reason = cstr(reason).strip()[:90]

	for item in doc.get("items") or []:
		if not cstr(item.get("dgii_reference_unit") or "").strip() and _is_empty_reference_quantity(
			item.get("dgii_reference_quantity")
		):
			item.dgii_reference_quantity = None


def _ecf_app_available():
	return (
		"dgii_encf" in frappe.get_installed_apps()
		and _has_doctype("ECF Document")
		and frappe.get_meta("Sales Invoice").has_field("dgii_ecf_type")
	)


def _clear_unissued_return_ecf_fields(doc):
	"""Clear e-CF metadata only on a return that has not reserved a fiscal sequence."""
	if cint(doc.get("docstatus") or 0) != 0:
		return

	if doc.get("name") and _get_invoice_ecf_document(doc.name):
		frappe.throw(
			_("This return already has an e-CF record; its fiscal sequence and history were preserved.")
		)

	for fieldname in (
		"dgii_ecf_type",
		"dgii_encf",
		"dgii_modification_code",
		"dgii_modification_reason",
	):
		setattr(doc, fieldname, None)


def _is_return_ecf_disabled(doc):
	pos_profile = doc.get("pos_profile")
	company = doc.get("company")
	if doc.get("return_against") and not pos_profile and not company:
		original = frappe.db.get_value(
			"Sales Invoice", doc.return_against, ["pos_profile", "company"], as_dict=True
		)
		if original:
			pos_profile = pos_profile or original.pos_profile
			company = company or original.company
	return not is_pos_ecf_enabled(pos_profile, company=company)


def _get_invoice_ecf_document(invoice_name):
	if not _has_doctype("ECF Document"):
		return None
	rows = frappe.get_all(
		"ECF Document",
		filters={"sales_invoice": invoice_name},
		fields=[
			"name",
			"ecf_type",
			"encf",
			"issue_date",
			"grand_total",
			"dgii_status",
			"buyer_rnc",
			"buyer_name",
			"company",
		],
		order_by="creation desc",
		limit_page_length=1,
	)
	return rows[0] if rows else None


def prepare_sales_invoice_credit_note(doc, method=None):
	"""Mark returns against an e-CF invoice as electronic credit notes."""
	if doc.doctype != "Sales Invoice" or not doc.get("is_return") or not doc.get("return_against"):
		return
	if _is_return_ecf_disabled(doc):
		_clear_unissued_return_ecf_fields(doc)
		return

	original = frappe.get_cached_doc("Sales Invoice", doc.return_against)
	if original.docstatus != 1:
		frappe.throw(_("The original invoice must be submitted before creating its electronic credit note."))
	if not _ecf_app_available():
		if doc.get("dgii_ecf_type") or original.get("dgii_ecf_type"):
			frappe.throw(_("Install and migrate dgii_encf before issuing an electronic credit note."))
		return

	original_ecf = _get_invoice_ecf_document(original.name)
	if not original_ecf:
		if original.get("dgii_ecf_type"):
			frappe.throw(
				_("The original invoice has an e-CF type but no associated ECF Document; the return cannot be issued fiscally.")
			)
		return

	if str(original_ecf.ecf_type) not in SUPPORTED_SOURCE_ECF_TYPES:
		frappe.throw(_("The original e-CF type cannot be modified by a POS credit note."))

	doc.dgii_ecf_type = CREDIT_NOTE_ECF_TYPE
	_set_credit_note_invoice_fields(doc, original_ecf)


def validate_sales_invoice_credit_note(doc, method=None):
	"""Validate the original accepted e-CF, buyer, and type-34 sequence before posting."""
	if doc.doctype != "Sales Invoice" or not doc.get("is_return") or not doc.get("return_against"):
		return
	if _is_return_ecf_disabled(doc):
		_clear_unissued_return_ecf_fields(doc)
		return
	if str(doc.get("dgii_ecf_type") or "") != CREDIT_NOTE_ECF_TYPE:
		prepare_sales_invoice_credit_note(doc)
	if str(doc.get("dgii_ecf_type") or "") != CREDIT_NOTE_ECF_TYPE:
		return
	if not _ecf_app_available():
		frappe.throw(_("Install and migrate dgii_encf before issuing an electronic credit note."))

	original = frappe.get_cached_doc("Sales Invoice", doc.return_against)
	if original.docstatus != 1:
		frappe.throw(_("The original invoice must be submitted before creating its electronic credit note."))
	original_ecf = _get_invoice_ecf_document(original.name)
	if not original_ecf:
		frappe.throw(_("The original invoice has no associated electronic fiscal receipt."))
	if str(original_ecf.ecf_type) not in SUPPORTED_SOURCE_ECF_TYPES:
		frappe.throw(_("The original e-CF type cannot be modified by a POS credit note."))
	_set_credit_note_invoice_fields(doc, original_ecf)
	if original_ecf.dgii_status not in ACCEPTED_DGII_STATUSES:
		frappe.throw(
			_("The original e-CF must be accepted by DGII before a credit note can be issued.")
		)
	if original.company != doc.company or original.customer != doc.customer:
		frappe.throw(_("The credit note must use the same company and customer as the original invoice."))
	if not frappe.db.exists("ECF Settings", doc.company):
		frappe.throw(_("Configure ECF Settings for company {0} before issuing a credit note.").format(doc.company))
	if CREDIT_NOTE_ECF_TYPE not in _available_sequences(doc.company, (CREDIT_NOTE_ECF_TYPE,)):
		frappe.throw(_("No active DGII sequence is available for electronic credit notes (e-CF 34)."))

	buyer_tax_id = normalize_tax_id(
		original.get("tax_id") or frappe.db.get_value("Customer", original.customer, "tax_id")
	)
	if len(buyer_tax_id) not in {9, 11}:
		frappe.throw(
			_("An RNC/Cédula with 9 or 11 digits is required on the original customer to issue e-CF 34.")
		)


def prepare_ecf_credit_note_document(doc, method=None):
	"""Attach the original e-CF reference and required DGII modification details."""
	if str(doc.get("ecf_type") or "") != CREDIT_NOTE_ECF_TYPE or not doc.get("sales_invoice"):
		return

	return_invoice = frappe.get_cached_doc("Sales Invoice", doc.sales_invoice)
	if not return_invoice.get("is_return") or not return_invoice.get("return_against"):
		return

	original_ecf = _get_invoice_ecf_document(return_invoice.return_against)
	if not original_ecf:
		frappe.throw(_("The e-CF 34 must reference the e-CF associated with the original invoice."))
	if doc.get("modified_ecf_document") and doc.modified_ecf_document != original_ecf.name:
		frappe.throw(_("The electronic credit note must modify the e-CF linked to its return_against invoice."))

	doc.modified_ecf_document = original_ecf.name
	doc.modified_ecf_encf = original_ecf.encf
	doc.modified_ecf_issue_date = original_ecf.issue_date
	doc.modified_ecf_total = abs(flt(original_ecf.grand_total))
	return_total = abs(Decimal(str(return_invoice.get("grand_total") or 0))).quantize(
		Decimal("0.01"), rounding=ROUND_HALF_UP
	)
	original_total = abs(Decimal(str(original_ecf.grand_total or 0))).quantize(
		Decimal("0.01"), rounding=ROUND_HALF_UP
	)
	default_modification_code = (
		MODIFICATION_CODE_FULL_ANNULMENT
		if abs(return_total - original_total) <= Decimal("0.01")
		else MODIFICATION_CODE_AMOUNT
	)
	doc.modification_code = default_modification_code
	reason = cstr(return_invoice.get("remarks") or "").strip() or DEFAULT_MODIFICATION_REASON
	doc.modification_reason = reason[:90]


def generate_credit_note_xml(doc, method=None):
	"""Generate the unsigned e-CF 34 XML after ERPNext submits its return invoice."""
	if (
		doc.doctype != "Sales Invoice"
		or not doc.get("is_return")
		or str(doc.get("dgii_ecf_type") or "") != CREDIT_NOTE_ECF_TYPE
	):
		return None
	if _is_return_ecf_disabled(doc):
		return None
	if not _ecf_app_available():
		frappe.throw(_("Install and migrate dgii_encf before generating the electronic credit note."))

	ecf_document = _get_invoice_ecf_document(doc.name)
	if not ecf_document or str(ecf_document.ecf_type) != CREDIT_NOTE_ECF_TYPE:
		frappe.throw(_("The electronic credit note record was not created for return invoice {0}.").format(doc.name))
	if frappe.db.get_value("ECF Document", ecf_document.name, "generated_xml"):
		return ecf_document.name

	from dgii_encf.dgii_encf.doctype.ecf_document import ecf_document as ecf_document_api

	generator = getattr(ecf_document_api, "generate_ecf_xml_for_document", None) or getattr(
		ecf_document_api, "generate_ecf_xml", None
	)
	if not generator:
		frappe.throw(_("The installed dgii_encf version does not expose an e-CF XML generator."))
	generator(ecf_document.name)
	if not frappe.db.get_value("ECF Document", ecf_document.name, "generated_xml"):
		frappe.throw(_("The e-CF 34 XML was not generated for return invoice {0}.").format(doc.name))
	return ecf_document.name


def get_credit_note_print_data(invoice_name):
	"""Return the modified invoice/e-CF labels needed by the local receipt fallback."""
	if not _ecf_app_available():
		return {}
	ecf_document = frappe.get_all(
		"ECF Document",
		filters={"sales_invoice": invoice_name, "ecf_type": CREDIT_NOTE_ECF_TYPE},
		fields=[
			"name",
			"encf",
			"dgii_status",
			"track_id",
			"modified_ecf_document",
			"modified_ecf_encf",
			"modification_code",
			"modification_reason",
		],
		order_by="creation desc",
		limit_page_length=1,
	)
	if not ecf_document:
		return {}

	note = ecf_document[0]
	modified_encf = note.modified_ecf_encf
	if not modified_encf and note.modified_ecf_document:
		modified_encf = frappe.db.get_value("ECF Document", note.modified_ecf_document, "encf")
	return {
		"dgii_encf": note.encf,
		"dgii_modified_invoice": frappe.db.get_value("Sales Invoice", invoice_name, "return_against"),
		"dgii_modified_ecf_encf": modified_encf,
		"dgii_modification_code": note.modification_code,
		"dgii_modification_reason": note.modification_reason,
		"dgii_ecf_status": note.dgii_status,
		"dgii_ecf_track_id": note.track_id,
	}


@frappe.whitelist()
def get_pos_credit_notes(pos_profile, search=None, limit=20, start=0):
	"""List all submitted e-CF 34 notes for an authorized POS Profile."""
	if not pos_profile:
		frappe.throw(_("POS Profile is required."))
	if not frappe.db.exists("DocType", "ECF Document") or not frappe.db.table_exists("ECF Document"):
		return {"credit_notes": [], "total_count": 0}

	has_profile_access = frappe.db.exists(
		"POS Profile User", {"parent": pos_profile, "user": frappe.session.user}
	)
	if not has_profile_access and not frappe.has_permission("Sales Invoice", "read"):
		frappe.throw(_("You do not have access to this POS Profile."), frappe.PermissionError)

	limit = max(1, min(cint(limit) or 20, 100))
	start = max(0, cint(start))
	params = {"pos_profile": pos_profile, "limit": limit, "start": start}
	where = [
		"ecf.ecf_type = '34'",
		"si.is_return = 1",
		"si.docstatus = 1",
		"si.pos_profile = %(pos_profile)s",
	]
	if search and cstr(search).strip():
		where.append(
			"(ecf.encf LIKE %(search)s OR si.name LIKE %(search)s OR si.return_against LIKE %(search)s "
			"OR si.customer LIKE %(search)s OR si.customer_name LIKE %(search)s "
			"OR original_ecf.encf LIKE %(search)s)"
		)
		params["search"] = f"%{cstr(search).strip()}%"
	where_clause = " AND ".join(where)

	total_count = frappe.db.sql(
		f"""
		SELECT COUNT(ecf.name) AS total_count
		FROM `tabECF Document` ecf
		INNER JOIN `tabSales Invoice` si ON si.name = ecf.sales_invoice
		LEFT JOIN `tabECF Document` original_ecf ON original_ecf.name = ecf.modified_ecf_document
		WHERE {where_clause}
		""",
		params,
		as_dict=True,
	)[0].total_count

	credit_notes = frappe.db.sql(
		f"""
		SELECT
			ecf.name AS ecf_document,
			ecf.encf,
			ecf.issue_date,
			ecf.grand_total,
			ecf.currency,
			ecf.dgii_status,
			ecf.track_id,
			ecf.sequence_usage_status,
			ecf.modification_code,
			ecf.modification_reason,
			COALESCE(NULLIF(ecf.modified_ecf_encf, ''), original_ecf.encf) AS modified_ecf_encf,
			si.name AS sales_invoice,
			si.return_against,
			si.customer,
			si.customer_name,
			si.posting_date
		FROM `tabECF Document` ecf
		INNER JOIN `tabSales Invoice` si ON si.name = ecf.sales_invoice
		LEFT JOIN `tabECF Document` original_ecf ON original_ecf.name = ecf.modified_ecf_document
		WHERE {where_clause}
		ORDER BY si.posting_date DESC, si.posting_time DESC, ecf.creation DESC
		LIMIT %(limit)s OFFSET %(start)s
		""",
		params,
		as_dict=True,
	)
	return {"credit_notes": credit_notes, "total_count": total_count or 0, "limit": limit, "start": start}