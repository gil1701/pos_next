"""POS integration with the optional dgii_encf app and local DGII RNC registry."""

import itertools
from importlib import import_module

import frappe
from frappe import _
from frappe.utils import cint, now_datetime

from pos_next.dgii_registry import (
	is_active_taxpayer_status,
	iter_dgii_registry_archive_records,
	iter_dgii_registry_records,
	normalize_tax_id,
)

REGISTRY_DOCTYPE = "POS DGII Registry"
TAXPAYER_DOCTYPE = "POS DGII Taxpayer"
ECF_API_PATH = "dgii_encf.dgii_encf.api.v1"


def _has_doctype(doctype):
	if not frappe.db.exists("DocType", doctype):
		return False
	meta = frappe.get_meta(doctype)
	return bool(meta.issingle or frappe.db.table_exists(doctype))


def _ecf_fields_available():
	if "dgii_encf" not in frappe.get_installed_apps():
		return False
	return frappe.get_meta("Sales Invoice").has_field("dgii_ecf_type")


def _get_ecf_api():
	"""Load dgii_encf's optional public integration API without a hard dependency."""
	try:
		if "dgii_encf" not in frappe.get_installed_apps():
			return None
		return import_module(ECF_API_PATH)
	except Exception:
		return None


def _is_global_ecf_enabled(company):
	"""Compatibility adapter to the centralized company-level e-CF switch."""
	ecf_api = _get_ecf_api()
	return bool(ecf_api and ecf_api.is_company_ecf_enabled(company))


def is_pos_ecf_enabled(pos_profile=None, company=None):
	"""Return whether POS settings and dgii_encf's central capability allow e-CF."""
	if pos_profile:
		if not _has_doctype("POS Settings"):
			return False
		settings_meta = frappe.get_meta("POS Settings")
		if not settings_meta.has_field("enable_electronic_invoicing"):
			return False
		enabled = frappe.db.get_value(
			"POS Settings", {"pos_profile": pos_profile}, "enable_electronic_invoicing"
		)
		if not cint(enabled):
			return False

	if not company and pos_profile:
		company = frappe.db.get_value("POS Profile", pos_profile, "company")
	ecf_api = _get_ecf_api()
	if not ecf_api or not company:
		return False
	try:
		return bool(ecf_api.get_capabilities(company, pos_profile=pos_profile).get("enabled"))
	except Exception:
		return False


def _available_sequences(company, ecf_types=None):
	"""Compatibility wrapper; the authoritative sequence check is in dgii_encf."""
	ecf_api = _get_ecf_api()
	if not ecf_api or not company:
		return set()
	if ecf_types is None:
		operation = "sale"
	else:
		normalized_types = tuple(str(value) for value in ecf_types)
		operation = (
			"credit_note"
			if "34" in normalized_types
			else "debit_note"
			if "33" in normalized_types
			else "sale"
		)
	try:
		capabilities = ecf_api.get_capabilities(company, operation=operation)
		available = set(capabilities.get("available_types") or [])
		return available if ecf_types is None else available.intersection(normalized_types)
	except Exception:
		return set()


def _registry_summary():
	registry_exists = _has_doctype(REGISTRY_DOCTYPE)
	if not _has_doctype(TAXPAYER_DOCTYPE):
		return {
			"available": False,
			"record_count": 0,
			"imported_at": None,
			"download_status": frappe.db.get_single_value(REGISTRY_DOCTYPE, "download_status")
			if registry_exists
			else "Not started",
		}
	record_count = (
		cint(frappe.db.get_single_value(REGISTRY_DOCTYPE, "record_count") or 0)
		if registry_exists
		else 0
	)
	return {
		"available": record_count > 0,
		"record_count": record_count,
		"imported_at": frappe.db.get_single_value(REGISTRY_DOCTYPE, "imported_at")
		if registry_exists
		else None,
		"download_status": frappe.db.get_single_value(REGISTRY_DOCTYPE, "download_status")
		if registry_exists
		else "Not started",
	}


def _can_update_registry():
	user = getattr(getattr(frappe, "session", None), "user", "Guest")
	return user != "Guest" and frappe.has_permission("Sales Invoice", "create")


def _requires_tax_id(ecf_type, grand_total):
	ecf_api = _get_ecf_api()
	return bool(ecf_api and ecf_api.requires_buyer_tax_id(ecf_type, grand_total))


@frappe.whitelist()
def get_pos_ecf_config(company=None, pos_profile=None):
	"""Return e-CF capabilities and setup state for the POS checkout UI."""
	if pos_profile:
		profile_company = frappe.db.get_value("POS Profile", pos_profile, "company")
		if company and profile_company and company != profile_company:
			frappe.throw(_("The POS Profile does not belong to the selected company."))
		company = company or profile_company

	pos_settings_enabled = True
	if pos_profile:
		pos_settings_enabled = bool(
			_has_doctype("POS Settings")
			and frappe.get_meta("POS Settings").has_field("enable_electronic_invoicing")
			and cint(frappe.db.get_value("POS Settings", {"pos_profile": pos_profile}, "enable_electronic_invoicing"))
		)
	if not _ecf_fields_available():
		return {
			"enabled": False,
			"pos_enabled": pos_settings_enabled,
			"ready": False,
			"available_types": [],
			"type_options": [],
			"registry": _registry_summary(),
			"can_update_registry": _can_update_registry(),
		}

	ecf_api = _get_ecf_api()
	if not ecf_api:
		capabilities = {"enabled": False, "settings_available": False, "available_types": [], "type_options": []}
	else:
		try:
			capabilities = ecf_api.get_capabilities(company, pos_profile=pos_profile, operation="sale")
		except Exception:
			capabilities = {"enabled": False, "settings_available": False, "available_types": [], "type_options": []}
	pos_enabled = pos_settings_enabled and bool(capabilities.get("enabled"))
	settings_available = bool(capabilities.get("settings_available"))
	available_types = capabilities.get("available_types") or []
	type_options = capabilities.get("type_options") or []
	if not pos_enabled:
		type_options = [{**option, "available": False} for option in type_options]
	registry = _registry_summary()
	return {
		"enabled": pos_enabled,
		"pos_enabled": pos_settings_enabled,
		"ready": pos_enabled and settings_available and bool(available_types),
		"available_types": available_types if pos_enabled else [],
		"type_options": type_options,
		"buyer_identity_policy": capabilities.get("buyer_identity_policy") or {},
		"api_version": capabilities.get("api_version"),
		"environment": capabilities.get("environment"),
		"settings_available": settings_available,
		"registry": registry,
		"can_update_registry": _can_update_registry(),
	}


@frappe.whitelist()
def lookup_taxpayer(tax_id, pos_profile=None, company=None):
	"""Look up an RNC/cédula in the locally imported official DGII file."""
	if not is_pos_ecf_enabled(pos_profile, company=company):
		frappe.throw(_("Electronic invoicing is disabled for this POS Profile or company."))
	if frappe.session.user == "Guest" or not frappe.has_permission("Sales Invoice", "create"):
		frappe.throw(_("You do not have permission to verify a taxpayer for a POS invoice."), frappe.PermissionError)

	normalized_tax_id = normalize_tax_id(tax_id)
	if len(normalized_tax_id) not in {9, 11}:
		frappe.throw(_("RNC/Cédula must contain 9 or 11 digits."), frappe.ValidationError)
	if not _has_doctype(TAXPAYER_DOCTYPE):
		frappe.throw(_("Import the official DGII taxpayer list before looking up an RNC/Cédula."))

	row = frappe.db.get_value(
		TAXPAYER_DOCTYPE,
		normalized_tax_id,
		[
			"tax_id",
			"legal_name",
			"trade_name",
			"status",
			"economic_activity",
			"business_start_date",
			"regime",
		],
		as_dict=True,
	)
	registry = _registry_summary()
	if not row:
		return {"found": False, "tax_id": normalized_tax_id, "registry": registry}

	return {
		"found": True,
		"tax_id": row.tax_id,
		"legal_name": row.legal_name,
		"trade_name": row.trade_name,
		"status": row.status,
		"active": is_active_taxpayer_status(row.status),
		"economic_activity": row.economic_activity,
		"business_start_date": row.business_start_date,
		"regime": row.regime,
		"registry": registry,
	}


@frappe.whitelist()
def import_taxpayer_registry(file_url):
	"""Replace the local taxpayer registry from an administrator-uploaded DGII CSV/TXT."""
	frappe.only_for("System Manager")
	if not _has_doctype(REGISTRY_DOCTYPE) or not _has_doctype(TAXPAYER_DOCTYPE):
		frappe.throw(_("Run bench migrate before importing the DGII taxpayer list."))
	if not file_url:
		frappe.throw(_("Attach the official DGII CSV/TXT file first."))

	file_name = frappe.db.get_value("File", {"file_url": file_url}, "name")
	if not file_name:
		frappe.throw(_("The attached DGII file could not be found."))
	file_doc = frappe.get_doc("File", file_name)
	if file_doc.attached_to_doctype != REGISTRY_DOCTYPE:
		frappe.throw(_("Attach the file to POS DGII Registry before importing it."))

	try:
		content = file_doc.get_content()
		if file_doc.file_name.lower().endswith(".zip"):
			records = iter_dgii_registry_archive_records(content)
		else:
			records = iter_dgii_registry_records(content)
		record_count, imported_at = _replace_taxpayer_registry(records)
	except (UnicodeDecodeError, ValueError) as error:
		frappe.throw(_(str(error)), frappe.ValidationError)

	return {
		"record_count": record_count,
		"message": _("Imported {0} DGII taxpayer records.").format(record_count),
	}


def _replace_taxpayer_registry(records, check_pause=None):
	"""Replace all imported rows in the current transaction after validating the first row."""
	iterator = iter(records)
	first_record = next(iterator, None)
	if first_record is None:
		raise ValueError("No se encontraron contribuyentes válidos en el archivo.")

	fields = (
		"name",
		"owner",
		"creation",
		"modified",
		"modified_by",
		"docstatus",
		"idx",
		"tax_id",
		"legal_name",
		"trade_name",
		"status",
		"economic_activity",
		"business_start_date",
		"regime",
	)
	imported_at = now_datetime()
	frappe.db.delete(TAXPAYER_DOCTYPE)
	batch = []
	record_count = 0
	for record in itertools.chain((first_record,), iterator):
		batch.append(
			[
				record["tax_id"],
				frappe.session.user,
				imported_at,
				imported_at,
				frappe.session.user,
				0,
				0,
				record["tax_id"],
				record["legal_name"],
				record["trade_name"],
				record["status"],
				record["economic_activity"],
				record["business_start_date"],
				record["regime"],
			]
		)
		if len(batch) == 1000:
			if check_pause:
				check_pause()
			frappe.db.bulk_insert(TAXPAYER_DOCTYPE, fields, batch)
			record_count += len(batch)
			batch.clear()
	if batch:
		if check_pause:
			check_pause()
		frappe.db.bulk_insert(TAXPAYER_DOCTYPE, fields, batch)
		record_count += len(batch)
	if check_pause:
		check_pause()

	frappe.db.set_single_value(REGISTRY_DOCTYPE, "imported_at", imported_at)
	frappe.db.set_single_value(REGISTRY_DOCTYPE, "record_count", record_count)
	frappe.db.set_single_value(REGISTRY_DOCTYPE, "last_success_at", imported_at)
	frappe.db.set_single_value(REGISTRY_DOCTYPE, "next_retry_at", None)
	frappe.db.set_single_value(REGISTRY_DOCTYPE, "last_error", "")
	return record_count, imported_at


def apply_pos_ecf_fields(invoice, request_data=None):
	"""Set and validate DGII fields for POS sales before saving or submitting."""
	if invoice.doctype != "Sales Invoice":
		return
	if not is_pos_ecf_enabled(invoice.get("pos_profile"), company=invoice.get("company")):
		if cint(invoice.get("docstatus") or 0) == 0:
			ecf_api = _get_ecf_api()
			if invoice.get("name") and (invoice.get("dgii_ecf_type") or invoice.get("dgii_encf")):
				if not ecf_api:
					frappe.throw(
						_("The e-CF history cannot be checked right now; fiscal fields were preserved."),
						frappe.ValidationError,
					)
				if ecf_api.get_ecf_for_invoice(invoice.name):
					frappe.throw(
						_("This invoice already has an e-CF record; its fiscal sequence and history were preserved.")
					)
			meta = frappe.get_meta("Sales Invoice")
			for fieldname in ("dgii_ecf_type", "dgii_encf"):
				if meta.has_field(fieldname):
					invoice.set(fieldname, None)
		return
	if invoice.get("is_return"):
		return
	ecf_api = _get_ecf_api()
	if not ecf_api:
		if (request_data or {}).get("dgii_ecf_type"):
			frappe.throw(_("Install and migrate the dgii_encf app to issue electronic fiscal receipts."))
		return
	if not frappe.get_meta("Sales Invoice").has_field("dgii_ecf_type"):
		frappe.throw(_("The e-CF fields are missing. Run bench migrate for dgii_encf."))

	request_data = request_data or {}
	prepared = ecf_api.prepare_pos_sales_invoice(invoice, request_data)
	ecf_type = prepared.get("ecf_type")
	if not ecf_type:
		return
	explicit_tax_id = request_data.get("dgii_customer_tax_id")
	tax_id = normalize_tax_id(prepared.get("buyer_tax_id") or explicit_tax_id)
	requires_tax_id = bool(prepared.get("requires_buyer_tax_id"))
	if not tax_id:
		if requires_tax_id:
			frappe.throw(_("La factura e-CF seleccionada requiere un RNC/Cédula verificado en el padrón DGII."))
		return
	if not explicit_tax_id and not requires_tax_id:
		return
	row = _get_active_taxpayer(tax_id)
	customer_tax_id = normalize_tax_id(
		frappe.db.get_value("Customer", invoice.customer, "tax_id") if invoice.get("customer") else ""
	)
	if customer_tax_id and customer_tax_id != row.tax_id:
		frappe.throw(_("El RNC/Cédula consultado no coincide con el identificador guardado en el cliente."))

	customer, created = _get_or_create_dgii_customer(row, invoice)
	invoice.customer = customer.name
	invoice.customer_name = customer.customer_name
	invoice.flags.pos_dgii_buyer_details = {
		"tax_id": row.tax_id,
		"legal_name": row.legal_name,
	}
	invoice.flags.pos_dgii_customer_name = customer.customer_name
	if created:
		invoice.flags.pos_dgii_customer_created = True


def apply_dgii_buyer_details(invoice):
	"""Apply the registry-verified buyer values after ERPNext fills invoice defaults."""
	buyer = invoice.flags.get("pos_dgii_buyer_details")
	if buyer:
		invoice.tax_id = buyer["tax_id"]
		invoice.customer_name = buyer["legal_name"]


def _get_active_taxpayer(tax_id):
	normalized_tax_id = normalize_tax_id(tax_id)
	if len(normalized_tax_id) not in {9, 11}:
		frappe.throw(_("RNC/Cédula must contain 9 or 11 digits."), frappe.ValidationError)
	if not _has_doctype(TAXPAYER_DOCTYPE):
		frappe.throw(_("Import the official DGII taxpayer list before issuing this e-CF."))
	row = frappe.db.get_value(
		TAXPAYER_DOCTYPE,
		normalized_tax_id,
		["tax_id", "legal_name", "trade_name", "status", "economic_activity", "regime"],
		as_dict=True,
	)
	if not row:
		frappe.throw(_("RNC/Cédula {0} is not present in the imported DGII list.").format(normalized_tax_id))
	if not is_active_taxpayer_status(row.status):
		frappe.throw(_("RNC/Cédula {0} is not active in the imported DGII list.").format(normalized_tax_id))
	return row


def build_dgii_customer_fields(taxpayer):
	"""Map the DGII registry columns to standard ERPNext and POS Next Customer fields."""
	tax_id = normalize_tax_id(taxpayer.get("tax_id"))
	if len(tax_id) not in {9, 11}:
		frappe.throw(_("RNC/Cédula must contain 9 or 11 digits."), frappe.ValidationError)
	return {
		"customer_name": taxpayer.get("legal_name"),
		"customer_type": "Company" if len(tax_id) == 9 else "Individual",
		"tax_id": tax_id,
		"custom_dgii_trade_name": taxpayer.get("trade_name"),
		"custom_dgii_taxpayer_status": taxpayer.get("status"),
		"custom_dgii_economic_activity": taxpayer.get("economic_activity"),
		"custom_dgii_business_start_date": taxpayer.get("business_start_date"),
		"custom_dgii_tax_regime": taxpayer.get("regime"),
	}


def _get_or_create_dgii_customer(taxpayer, invoice):
	"""Find a Customer by normalized RNC/Cédula or create it from verified DGII data."""
	from pos_next.api.customers import _resolve_leaf_customer_group, _resolve_leaf_territory

	fields = build_dgii_customer_fields(taxpayer)
	matches = frappe.db.sql(
		"""
		SELECT name
		FROM `tabCustomer`
		WHERE REGEXP_REPLACE(COALESCE(tax_id, ''), '[^0-9]', '') = %s
		ORDER BY creation
		LIMIT 2
		""",
		(fields["tax_id"],),
		as_dict=True,
	)
	if len(matches) > 1:
		frappe.throw(_("More than one Customer has this RNC/Cédula; resolve the duplicates before invoicing."))

	meta = frappe.get_meta("Customer")
	customer_values = {key: value for key, value in fields.items() if meta.has_field(key) and value}
	if matches:
		customer = frappe.get_doc("Customer", matches[0].name)
		if not frappe.has_permission("Customer", ptype="write", doc=customer):
			frappe.throw(_("You do not have permission to update the DGII customer record."), frappe.PermissionError)
		changed = False
		for fieldname, value in customer_values.items():
			if customer.get(fieldname) != value:
				customer.set(fieldname, value)
				changed = True
		if changed:
			customer.save(ignore_permissions=True)
		return customer, False

	if not frappe.has_permission("Customer", ptype="create"):
		frappe.throw(_("You do not have permission to create a Customer for this e-CF."), frappe.PermissionError)

	pos_profile = invoice.get("pos_profile")
	profile = frappe.get_cached_doc("POS Profile", pos_profile) if pos_profile else None
	customer_values.update(
		{
			"customer_group": _resolve_leaf_customer_group(
				profile.get("customer_group") if profile and meta.has_field("customer_group") else None
			),
			"territory": _resolve_leaf_territory(
				profile.get("territory") if profile and meta.has_field("territory") else None
			),
		}
	)
	customer = frappe.get_doc({"doctype": "Customer", **customer_values})
	previous_company = getattr(frappe.flags, "pos_next_customer_company", None)
	previous_profile = getattr(frappe.flags, "pos_next_customer_pos_profile", None)
	frappe.flags.pos_next_customer_company = invoice.get("company")
	frappe.flags.pos_next_customer_pos_profile = invoice.get("pos_profile")
	try:
		customer.insert(ignore_permissions=True)
	finally:
		frappe.flags.pos_next_customer_company = previous_company
		frappe.flags.pos_next_customer_pos_profile = previous_profile
	return customer, True


@frappe.whitelist()
def get_pos_invoice_ecf_number(invoice_name):
	"""Return the e-NCF for a POS invoice through dgii_encf's public API."""
	if not invoice_name:
		return None
	ecf_api = _get_ecf_api()
	if not ecf_api:
		return None
	metadata = ecf_api.get_sales_invoice_receipt_metadata(invoice_name)
	return metadata.get("dgii_encf") if metadata else None


def get_pos_invoice_ecf_numbers(invoice_names, pos_profile=None):
	"""Return e-NCF numbers for a page of POS invoices through dgii_encf."""
	if not invoice_names:
		return {}
	if isinstance(invoice_names, str):
		invoice_names = [invoice_names]

	ecf_api = _get_ecf_api()
	if not ecf_api:
		return {}

	batch_lookup = getattr(ecf_api, "get_sales_invoice_ecf_numbers", None)
	if callable(batch_lookup):
		return batch_lookup(invoice_names, pos_profile=pos_profile) or {}

	metadata_lookup = getattr(ecf_api, "get_sales_invoice_receipt_metadata", None)
	if not callable(metadata_lookup):
		return {}

	return {
		invoice_name: metadata["dgii_encf"]
		for invoice_name in invoice_names
		if (metadata := metadata_lookup(invoice_name)) and metadata.get("dgii_encf")
	}


@frappe.whitelist()
def get_pos_invoice_ecf_expiry_date(invoice_name):
	"""Return the expiry date of the sequence used for a POS invoice's e-CF."""
	if not invoice_name:
		return None
	ecf_api = _get_ecf_api()
	if not ecf_api:
		return None
	metadata = ecf_api.get_sales_invoice_receipt_metadata(invoice_name)
	return metadata.get("sequence_expiry_date") if metadata else None


@frappe.whitelist()
def get_pos_invoice_issuer_tax_id(invoice_name):
	"""Return the issuing Company's tax ID for an e-CF POS invoice."""
	if not invoice_name:
		return None
	ecf_api = _get_ecf_api()
	if not ecf_api:
		return None
	metadata = ecf_api.get_sales_invoice_receipt_metadata(invoice_name)
	return metadata.get("company_tax_id") if metadata else None


@frappe.whitelist()
def get_pos_invoice_ecf_qr(invoice_name):
	"""Return the official DGII QR data for a signed and accepted POS invoice."""
	if not invoice_name:
		return None
	ecf_api = _get_ecf_api()
	if not ecf_api:
		return None
	return ecf_api.get_sales_invoice_qr(invoice_name)