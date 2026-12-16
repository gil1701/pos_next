"""POS integration for DGII electronic credit and debit notes."""

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

import frappe
from frappe import _
from frappe.utils import cint, cstr, flt

from pos_next.api.dgii import _available_sequences, _has_doctype
from pos_next.dgii_registry import normalize_tax_id


CREDIT_NOTE_ECF_TYPE = "34"
DEBIT_NOTE_ECF_TYPE = "33"
SUPPORTED_SOURCE_ECF_TYPES = {"31", "32", "44", "45"}
ACCEPTED_DGII_STATUSES = {"Aceptado", "Aceptado condicional"}
MODIFICATION_CODE_AMOUNT = "3 - Corrige los montos del NCF modificado"
MODIFICATION_CODE_FULL_ANNULMENT = "1 - Anula el NCF modificado (anulación total)"
DEFAULT_MODIFICATION_REASON = "Devolución de productos POS"
RFCE_THRESHOLD_DOP = Decimal("250000")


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
	if not is_pos_ecf_enabled(profile, company=company):
		frappe.throw(_("Electronic invoicing must be enabled for this POS Profile and company."))
	if not _ecf_app_available():
		frappe.throw(_("Install and migrate dgii_encf before issuing an electronic debit note."))
	if DEBIT_NOTE_ECF_TYPE not in _available_sequences(company, (DEBIT_NOTE_ECF_TYPE,)):
		frappe.throw(_("No active DGII sequence is available for electronic debit notes (e-CF 33)."))

	source_name = doc.get("return_against")
	if not source_name:
		frappe.throw(_("Select the original invoice for this electronic debit note."))
	original = frappe.get_cached_doc("Sales Invoice", source_name)
	if original.docstatus != 1 or original.get("is_return") or original.get("is_debit_note"):
		frappe.throw(_("The original must be a submitted invoice, not another credit or debit note."))
	if original.company != company or original.customer != doc.get("customer"):
		frappe.throw(_("The debit note must use the same company and customer as the original invoice."))

	original_ecf = _get_invoice_ecf_document(original.name)
	if not original_ecf or str(original_ecf.ecf_type) not in SUPPORTED_SOURCE_ECF_TYPES:
		frappe.throw(_("The original invoice must have a supported associated e-CF."))
	try:
		from dgii_encf.dgii_encf.doctype.ecf_document.debit_note_utils import (
			validate_debit_note_source,
		)

		validate_debit_note_source(original, original_ecf)
	except ValueError as error:
		frappe.throw(_(str(error)))

	flags = getattr(doc, "flags", None)
	if flags is not None:
		flags.pos_next_ecf_debit_note_profile = profile
	return original, original_ecf


def _set_debit_note_invoice_fields(doc, original_ecf):
	doc.dgii_ecf_type = DEBIT_NOTE_ECF_TYPE
	doc.dgii_modified_ecf_document = original_ecf.name
	doc.dgii_modification_code = MODIFICATION_CODE_AMOUNT
	reason = cstr(doc.get("dgii_modification_reason") or doc.get("remarks") or "").strip()
	if not reason:
		frappe.throw(_("Enter the reason for the electronic debit note."))
	if len(reason) > 90:
		frappe.throw(_("The electronic debit-note reason cannot exceed 90 characters."))
	doc.dgii_modification_reason = reason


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
			"sales_invoice",
			"ecf_type",
			"encf",
			"issue_date",
			"grand_total",
			"currency",
			"dgii_status",
			"buyer_rnc",
			"buyer_foreign_id",
			"buyer_name",
			"company",
		],
		order_by="creation desc",
		limit_page_length=1,
	)
	return rows[0] if rows else None


def _credit_note_requires_buyer_identity(original, original_ecf):
	"""Apply the type-32 buyer-identification exception using its DOP total."""
	if str(original_ecf.get("ecf_type") or "") != "32":
		return True

	currency = cstr(original_ecf.get("currency") or original.get("currency") or "DOP").strip().upper()
	if currency == "DOP":
		total = original_ecf.get("grand_total")
	else:
		total = original.get("base_grand_total")
		if total in (None, ""):
			return True

	try:
		return Decimal(str(total)) >= RFCE_THRESHOLD_DOP
	except (InvalidOperation, TypeError, ValueError):
		return True


def prepare_sales_invoice_credit_note(doc, method=None):
	"""Mark returns against an e-CF invoice as electronic credit notes."""
	if doc.doctype != "Sales Invoice":
		return
	if _is_pos_debit_note(doc):
		prepare_sales_invoice_debit_note(doc)
		return
	if not doc.get("is_return") or not doc.get("return_against"):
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
	if doc.doctype != "Sales Invoice":
		return
	if _is_pos_debit_note(doc):
		validate_sales_invoice_debit_note(doc)
		return
	if not doc.get("is_return") or not doc.get("return_against"):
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

	if not _credit_note_requires_buyer_identity(original, original_ecf):
		return

	buyer_tax_id = normalize_tax_id(
		original_ecf.get("buyer_rnc")
		or original.get("tax_id")
		or frappe.db.get_value("Customer", original.customer, "tax_id")
	)
	buyer_foreign_id = cstr(original_ecf.get("buyer_foreign_id") or "").strip()
	buyer_name = cstr(
		original_ecf.get("buyer_name")
		or original.get("customer_name")
		or frappe.db.get_value("Customer", original.customer, "customer_name")
	).strip()
	if (len(buyer_tax_id) not in {9, 11} and not buyer_foreign_id) or not buyer_name:
		frappe.throw(
			_("The original e-CF must contain a buyer RNC/Cédula or foreign identifier, and a buyer name, to issue e-CF 34.")
		)


def prepare_sales_invoice_debit_note(doc, method=None):
	"""Prepare a POS debit note as a native, non-stock Sales Invoice."""
	if not _is_pos_debit_note(doc):
		return
	profile = doc.get("pos_profile")
	original, original_ecf = _get_pos_debit_note_context(doc, profile)
	reason = cstr(doc.get("dgii_modification_reason") or doc.get("remarks") or "").strip()
	from dgii_encf.dgii_encf.doctype.ecf_document.debit_note_utils import (
		prepare_debit_note_document,
	)

	prepare_debit_note_document(doc, original.name, original_ecf.name)
	doc.dgii_ecf_type = DEBIT_NOTE_ECF_TYPE
	doc.dgii_modified_ecf_document = original_ecf.name
	doc.dgii_modification_code = MODIFICATION_CODE_AMOUNT
	doc.dgii_modification_reason = reason or None
	if getattr(getattr(doc, "meta", None), "has_field", lambda fieldname: False)(
		"posa_pos_opening_shift"
	):
		doc.posa_pos_opening_shift = None
	if doc.flags:
		doc.flags.pos_next_ecf_debit_note_profile = profile
	_set_debit_note_invoice_fields(doc, original_ecf)


def validate_sales_invoice_debit_note(doc, method=None):
	"""Revalidate the POS profile, original e-CF, and type-33 sequence before submit."""
	profile = getattr(doc, "flags", {}).get("pos_next_ecf_debit_note_profile")
	original, original_ecf = _get_pos_debit_note_context(doc, profile)
	_set_debit_note_invoice_fields(doc, original_ecf)
	if cint(doc.get("update_stock")) or doc.get("payments"):
		frappe.throw(_("An electronic debit note cannot create POS payments or stock movements."))
	if str(doc.get("dgii_ecf_type") or "") != DEBIT_NOTE_ECF_TYPE:
		frappe.throw(_("A POS debit note must use e-CF type 33."))
	if doc.get("return_against") != original.name:
		frappe.throw(_("The debit note must reference its original invoice."))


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
	doc.buyer_rnc = original_ecf.get("buyer_rnc")
	doc.buyer_foreign_id = original_ecf.get("buyer_foreign_id")
	doc.buyer_name = original_ecf.get("buyer_name")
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


def get_credit_note_print_data(invoice_name):
	"""Return note 34 data for existing local receipt consumers."""
	return get_ecf_note_print_data(invoice_name, CREDIT_NOTE_ECF_TYPE)


def get_debit_note_print_data(invoice_name):
	"""Return note 33 data from its ECF Document for local receipt consumers."""
	return get_ecf_note_print_data(invoice_name, DEBIT_NOTE_ECF_TYPE)


def get_ecf_note_print_data(invoice_name, ecf_type=None):
	"""Return note status and original e-CF reference from ECF Document."""
	if not _ecf_app_available():
		return {}
	ecf_type = str(ecf_type or frappe.db.get_value("Sales Invoice", invoice_name, "dgii_ecf_type") or "")
	if ecf_type not in {CREDIT_NOTE_ECF_TYPE, DEBIT_NOTE_ECF_TYPE}:
		return {}
	ecf_document = frappe.get_all(
		"ECF Document",
		filters={"sales_invoice": invoice_name, "ecf_type": ecf_type},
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
	if not _ecf_app_available():
		frappe.throw(_("Install and migrate dgii_encf before creating an electronic debit note."))
	if DEBIT_NOTE_ECF_TYPE not in _available_sequences(company, (DEBIT_NOTE_ECF_TYPE,)):
		frappe.throw(_("No active DGII sequence is available for electronic debit notes (e-CF 33)."))

	limit = max(1, min(cint(limit) or 20, 100))
	start = max(0, cint(start))
	params = {"company": company, "limit": limit, "start": start}
	where = [
		"ecf.company = %(company)s",
		"ecf.ecf_type IN ('31', '32', '44', '45')",
		"si.docstatus = 1",
		"COALESCE(si.is_return, 0) = 0",
		"COALESCE(si.is_debit_note, 0) = 0",
	]
	if search and cstr(search).strip():
		where.append(
			"(ecf.encf LIKE %(search)s OR si.name LIKE %(search)s "
			"OR si.customer LIKE %(search)s OR si.customer_name LIKE %(search)s)"
		)
		params["search"] = f"%{cstr(search).strip()}%"
	return frappe.db.sql(
		f"""
		SELECT DISTINCT
			si.name,
			si.customer,
			si.customer_name,
			si.posting_date,
			si.posting_time,
			si.grand_total,
			ecf.ecf_type,
			ecf.encf,
			ecf.dgii_status AS status
		FROM `tabECF Document` ecf
		INNER JOIN `tabSales Invoice` si ON si.name = ecf.sales_invoice
		WHERE {' AND '.join(where)}
		ORDER BY si.posting_date DESC, si.posting_time DESC, si.name DESC
		LIMIT %(limit)s OFFSET %(start)s
		""",
		params,
		as_dict=True,
	)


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
	from dgii_encf.dgii_encf.doctype.ecf_document.debit_note_utils import (
		prepare_debit_note_document,
	)

	prepare_debit_note_document(debit_note, original.name, original_ecf.name)
	debit_note.pos_profile = pos_profile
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