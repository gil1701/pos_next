"""POS integration with the optional dgii_encf app and local DGII RNC registry."""

import itertools
from importlib import import_module

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate, now_datetime, today

from pos_next.dgii_registry import (
	is_active_taxpayer_status,
	iter_dgii_registry_archive_records,
	iter_dgii_registry_records,
	normalize_tax_id,
)

REGISTRY_DOCTYPE = "POS DGII Registry"
TAXPAYER_DOCTYPE = "POS DGII Taxpayer"
ECF_TYPES = ("31", "32", "44", "45")
TAXPAYER_REQUIRED_ECF_TYPES = ("31", "44", "45")
RFCE_THRESHOLD_DOP = 250000


def _has_doctype(doctype):
	if not frappe.db.exists("DocType", doctype):
		return False
	meta = frappe.get_meta(doctype)
	return bool(meta.issingle or frappe.db.table_exists(doctype))


def _ecf_fields_available():
	if "dgii_encf" not in frappe.get_installed_apps():
		return False
	return frappe.get_meta("Sales Invoice").has_field("dgii_ecf_type")


def _is_global_ecf_enabled(company):
	"""Read dgii_encf's company-level pause without importing it at module load."""
	if "dgii_encf" not in frappe.get_installed_apps():
		return False
	if not company:
		return False

	try:
		feature_control = import_module(
			"dgii_encf.dgii_encf.doctype.ecf_settings.feature_control"
		)
		check_enabled = getattr(feature_control, "is_electronic_invoicing_enabled", None)
		if not callable(check_enabled):
			return False
		return bool(check_enabled(company))
	except Exception:
		# Fail closed for e-CF while allowing ordinary ERPNext invoices to continue.
		return False


def is_pos_ecf_enabled(pos_profile=None, company=None):
	"""Return whether both the POS and company settings allow new e-CFs."""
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
	return _is_global_ecf_enabled(company)


def _available_sequences(company, ecf_types=ECF_TYPES):
	if not company or not _has_doctype("ECF Sequence"):
		return set()

	sequences = frappe.get_all(
		"ECF Sequence",
		filters={"company": company, "disabled": 0, "ecf_type": ["in", list(ecf_types)]},
		fields=["ecf_type", "next_number", "last_number", "expiry_date"],
	)
	available = set()
	for sequence in sequences:
		try:
			if not sequence.next_number or int(sequence.next_number) > int(sequence.last_number or 0):
				continue
		except (TypeError, ValueError):
			continue
		if sequence.expiry_date and getdate(sequence.expiry_date) < getdate(today()):
			continue
		available.add(str(sequence.ecf_type))
	return available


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
	return str(ecf_type) in TAXPAYER_REQUIRED_ECF_TYPES or (
		str(ecf_type) == "32" and flt(grand_total) >= RFCE_THRESHOLD_DOP
	)


@frappe.whitelist()
def get_pos_ecf_config(company=None, pos_profile=None):
	"""Return e-CF capabilities and setup state for the POS checkout UI."""
	if pos_profile:
		profile_company = frappe.db.get_value("POS Profile", pos_profile, "company")
		if company and profile_company and company != profile_company:
			frappe.throw(_("The POS Profile does not belong to the selected company."))
		company = company or profile_company

	pos_enabled = is_pos_ecf_enabled(pos_profile, company=company)
	if not _ecf_fields_available():
		return {
			"enabled": False,
			"pos_enabled": pos_enabled,
			"ready": False,
			"available_types": [],
			"registry": _registry_summary(),
			"can_update_registry": _can_update_registry(),
		}

	settings_available = bool(company and frappe.db.exists("ECF Settings", company))
	available_types = sorted(_available_sequences(company)) if pos_enabled else []
	registry = _registry_summary()
	return {
		"enabled": pos_enabled,
		"pos_enabled": pos_enabled,
		"ready": pos_enabled and settings_available and bool(available_types),
		"available_types": available_types,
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
			if (
				invoice.get("name")
				and _has_doctype("ECF Document")
				and frappe.db.exists("ECF Document", {"sales_invoice": invoice.name})
			):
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
	if "dgii_encf" not in frappe.get_installed_apps():
		if (request_data or {}).get("dgii_ecf_type"):
			frappe.throw(_("Install and migrate the dgii_encf app to issue electronic fiscal receipts."))
		return
	if not frappe.get_meta("Sales Invoice").has_field("dgii_ecf_type"):
		frappe.throw(_("The e-CF fields are missing. Run bench migrate for dgii_encf."))

	request_data = request_data or {}
	ecf_type = str(request_data.get("dgii_ecf_type") or invoice.get("dgii_ecf_type") or "").strip()
	if not ecf_type and int(flt(invoice.get("is_pos"))):
		ecf_type = "32"
	if not ecf_type:
		return
	if ecf_type not in ECF_TYPES:
		frappe.throw(
			_("POS sales can issue e-CF 31, 32, 44 (Special Regimes), or 45 (Governmental).")
		)
	if not invoice.company or not frappe.db.exists("ECF Settings", invoice.company):
		frappe.throw(_("Configure ECF Settings for company {0} before completing POS sales.").format(invoice.company))
	if ecf_type not in _available_sequences(invoice.company):
		frappe.throw(
			_("No hay una secuencia DGII vigente y disponible para el e-CF {0} de esta empresa.").format(ecf_type)
		)

	invoice.dgii_ecf_type = ecf_type
	explicit_tax_id = request_data.get("dgii_customer_tax_id")
	tax_id = normalize_tax_id(explicit_tax_id or invoice.get("tax_id"))
	if not tax_id and invoice.get("customer"):
		tax_id = normalize_tax_id(frappe.db.get_value("Customer", invoice.customer, "tax_id"))

	requires_tax_id = _requires_tax_id(ecf_type, invoice.get("grand_total"))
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
def get_pos_invoice_ecf_expiry_date(invoice_name):
	"""Return the expiry date of the sequence used for a POS invoice's e-CF."""
	if not invoice_name:
		return None
	if not frappe.has_permission("Sales Invoice", "read", invoice_name):
		frappe.throw(_("You do not have permission to view this invoice."), frappe.PermissionError)
	if "dgii_encf" not in frappe.get_installed_apps() or not _has_doctype("ECF Document"):
		return None

	filters = {"sales_invoice": invoice_name}
	if frappe.get_meta("Sales Invoice").has_field("dgii_encf"):
		encf = frappe.db.get_value("Sales Invoice", invoice_name, "dgii_encf")
		if encf:
			filters["encf"] = encf

	ecfs = frappe.get_all(
		"ECF Document",
		filters=filters,
		fields=["ecf_sequence", "sequence_expiry_date"],
		order_by="creation desc",
		limit_page_length=1,
	)
	if not ecfs:
		return None

	ecf = ecfs[0]
	expiry_date = ecf.get("sequence_expiry_date")
	if not expiry_date and ecf.get("ecf_sequence") and _has_doctype("ECF Sequence"):
		expiry_date = frappe.db.get_value("ECF Sequence", ecf.get("ecf_sequence"), "expiry_date")
	if not expiry_date:
		return None

	return getdate(expiry_date).strftime("%d-%m-%Y")


@frappe.whitelist()
def get_pos_invoice_issuer_tax_id(invoice_name):
	"""Return the issuing Company's tax ID for an e-CF POS invoice."""
	if not invoice_name:
		return None
	if not frappe.has_permission("Sales Invoice", "read", invoice_name):
		frappe.throw(_("You do not have permission to view this invoice."), frappe.PermissionError)

	invoice = frappe.get_doc("Sales Invoice", invoice_name)
	if not invoice.get("dgii_ecf_type") or not invoice.get("company"):
		return None

	return frappe.db.get_value("Company", invoice.company, "tax_id")


@frappe.whitelist()
def get_pos_invoice_ecf_qr(invoice_name):
	"""Return the official DGII QR data for a signed and accepted POS invoice."""
	if not invoice_name:
		return None
	if not frappe.has_permission("Sales Invoice", "read", invoice_name):
		frappe.throw(_("You do not have permission to view this invoice."), frappe.PermissionError)
	if "dgii_encf" not in frappe.get_installed_apps() or not frappe.db.exists("DocType", "ECF Document"):
		return None

	ecfs = frappe.get_all(
		"ECF Document",
		filters={"sales_invoice": invoice_name},
		fields=["name", "dgii_status", "track_id"],
		order_by="creation desc",
		limit_page_length=5,
	)
	if not ecfs:
		return None

	from dgii_encf.dgii_encf.doctype.ecf_document.printing import (
		DGII_ENVIRONMENTS,
		_make_qr_svg_data_uri,
		build_dgii_qr_url,
		extract_ecf_print_data,
	)
	from dgii_encf.dgii_encf.doctype.ecf_document.schema_validation import validate_ecf_xml
	from dgii_encf.dgii_encf.doctype.ecf_document.signing import verify_xml_signature

	for ecf_row in ecfs:
		status = _refresh_ecf_status_for_print(ecf_row)
		if status not in {"Aceptado", "Aceptado condicional"}:
			continue

		ecf = frappe.get_doc("ECF Document", ecf_row.name)
		if not ecf.signed_xml or ecf.dgii_environment not in DGII_ENVIRONMENTS:
			continue

		file_name = frappe.db.get_value("File", {"file_url": ecf.signed_xml}, "name")
		if not file_name:
			continue
		signed_file = frappe.get_doc("File", file_name)
		if not signed_file.is_private:
			frappe.throw(_("The signed e-CF XML must be private to generate its DGII QR."))
		signed_content = signed_file.get_content()
		expected_buyer_rnc = (
			None
			if str(ecf.ecf_type) in {"46", "47"} or ecf.buyer_foreign_id
			else ecf.buyer_rnc
		)
		try:
			validate_ecf_xml(
				signed_content,
				ecf.ecf_type,
				ecf.encf,
				expected_rnc_emisor=frappe.db.get_value("Company", ecf.company, "tax_id"),
				expected_rnc_comprador=expected_buyer_rnc,
				expected_issue_date=getdate(ecf.issue_date).strftime("%d-%m-%Y"),
				expected_total=ecf.grand_total,
			)
			verify_xml_signature(signed_content)
			data = extract_ecf_print_data(signed_content)
			if data["ecf_type"] != str(ecf.ecf_type):
				raise ValueError("El tipo de e-CF del XML no coincide con el documento.")
			qr_url = build_dgii_qr_url(
				ecf_type=data["ecf_type"],
				environment=ecf.dgii_environment,
				issuer_rnc=data["issuer"]["tax_id"],
				buyer_rnc=data["buyer"]["tax_id"],
				encf=data["encf"],
				issue_date=data["issue_date"],
				total=data["totals"].get("MontoTotal"),
				signature_datetime=data["signature_datetime"],
				security_code=data["security_code"],
				currency=ecf.currency or "DOP",
			)
			qr_data_uri = _make_qr_svg_data_uri(qr_url)
		except ValueError as error:
			frappe.throw(_(str(error)), frappe.ValidationError)
		return {
			"qr_data_uri": qr_data_uri,
			"security_code": data["security_code"],
			"signature_datetime": data["signature_datetime"],
		}

	return None


def _refresh_ecf_status_for_print(ecf):
	"""Refresh a submitted e-CF's TrackId status before deciding whether to print its QR."""
	status = ecf.get("dgii_status")
	if status not in {"Enviado", "En proceso"} or not ecf.get("track_id"):
		return status

	ecf_name = ecf.get("name")
	if not frappe.has_permission("ECF Document", "write", ecf_name):
		return status

	try:
		result = _query_ecf_dgii_status(ecf_name)
	except Exception:
		return frappe.db.get_value("ECF Document", ecf_name, "dgii_status") or status

	return (
		(result or {}).get("status")
		or frappe.db.get_value("ECF Document", ecf_name, "dgii_status")
		or status
	)


def _query_ecf_dgii_status(ecf_name):
	"""Call dgii_encf's existing, permission-checked TrackId status query."""
	from dgii_encf.dgii_encf.doctype.ecf_document.ecf_document import query_dgii_status

	return query_dgii_status(ecf_name)