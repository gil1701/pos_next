"""DGII payment classification helpers for POS invoices and later collections."""

import frappe
from frappe import _
from frappe.utils import flt

MODE_OF_PAYMENT_FIELD = "posnext_dgii_payment_method"
PAYMENT_ENTRY_FIELD = "dgii_payment_method"
INVOICE_PAYMENT_FIELD = "dgii_payment_method"

PAYMENT_METHOD_OPTIONS = (
	"Efectivo",
	"Cheque",
	"Transferencia",
	"Depósito",
	"Tarjeta de débito",
	"Tarjeta de crédito",
	"Bono o certificado de regalo",
	"Permuta",
	"Notas de crédito",
	"Otra forma",
)


def _get_value(doc, fieldname, default=None):
	if isinstance(doc, dict):
		return doc.get(fieldname, default)
	getter = getattr(doc, "get", None)
	if getter:
		return getter(fieldname, default)
	return getattr(doc, fieldname, default)


def _set_value(doc, fieldname, value):
	if isinstance(doc, dict):
		doc[fieldname] = value
	elif hasattr(doc, "set"):
		doc.set(fieldname, value)
	else:
		setattr(doc, fieldname, value)


def _has_field(doctype, fieldname):
	try:
		return bool(frappe.get_meta(doctype).has_field(fieldname))
	except Exception:
		return False


def _dgii_is_installed():
	return "dgii_encf" in frappe.get_installed_apps()


def _requires_dgii_payment_method(invoice):
	if not _dgii_is_installed():
		return False

	# POS Next writes e-CF types here. Keep support for legacy B02 metadata used
	# by installations that still classify fiscal receipts as NCF documents.
	if str(_get_value(invoice, "dgii_ecf_type") or "").strip():
		return True
	return any(
		str(_get_value(invoice, fieldname) or "").strip().upper() in {"B02", "02"}
		for fieldname in ("ncf_type", "dgii_ncf_type", "dgii_document_type")
	)


def get_mode_of_payment_dgii_method(mode_of_payment):
	"""Return the explicitly configured DGII classification for a payment mode."""
	if not mode_of_payment or not _has_field("Mode of Payment", MODE_OF_PAYMENT_FIELD):
		return None

	method = frappe.db.get_value("Mode of Payment", mode_of_payment, MODE_OF_PAYMENT_FIELD)
	return method if method in PAYMENT_METHOD_OPTIONS else None


def _raise_missing_classification(mode_of_payment):
	frappe.throw(
		_(
			"Configure a valid DGII payment method for Mode of Payment {0} before submitting this fiscal invoice."
		).format(mode_of_payment or _("(not specified)"))
	)


def apply_sales_invoice_payment_classifications(invoice):
	"""Persist the configured classification on each actual Sales Invoice payment row.

	This annotates the existing POS payment rows only. It must not create Payment
	Entries: ERPNext posts these payments as part of the POS Sales Invoice.
	"""
	payments = _get_value(invoice, "payments") or []
	if not payments:
		return

	require_classification = _requires_dgii_payment_method(invoice)
	if not _has_field("Sales Invoice Payment", INVOICE_PAYMENT_FIELD):
		if require_classification:
			frappe.throw(
				_("POS Next DGII payment fields are missing. Run bench migrate before submitting fiscal payments.")
			)
		return

	mode_field_exists = _has_field("Mode of Payment", MODE_OF_PAYMENT_FIELD)
	if require_classification and not mode_field_exists:
		frappe.throw(
			_("POS Next DGII payment settings are missing. Run bench migrate before submitting fiscal payments.")
		)

	methods_by_mode = {}
	for payment in payments:
		amount = flt(_get_value(payment, "amount") or 0)
		if not amount:
			_set_value(payment, INVOICE_PAYMENT_FIELD, None)
			continue

		mode_of_payment = _get_value(payment, "mode_of_payment")
		if mode_of_payment not in methods_by_mode:
			methods_by_mode[mode_of_payment] = get_mode_of_payment_dgii_method(mode_of_payment)
		method = methods_by_mode[mode_of_payment]
		if require_classification and not method:
			_raise_missing_classification(mode_of_payment)
		_set_value(payment, INVOICE_PAYMENT_FIELD, method)


def apply_payment_entry_classification(payment_entry, invoice):
	"""Set dgii_payment_method before a later-collection Payment Entry is saved."""
	require_classification = _requires_dgii_payment_method(invoice)
	if not _has_field("Payment Entry", PAYMENT_ENTRY_FIELD):
		if require_classification:
			frappe.throw(
				_("dgii_encf payment classification is unavailable. Run bench migrate before recording this payment.")
			)
		return None

	mode_of_payment = _get_value(payment_entry, "mode_of_payment")
	method = get_mode_of_payment_dgii_method(mode_of_payment)
	if require_classification and not method:
		_raise_missing_classification(mode_of_payment)
	_set_value(payment_entry, PAYMENT_ENTRY_FIELD, method)
	return method


def _ensure_base_outstanding_amount_for_dgii(invoice):
	"""Provide the company-currency balance expected by dgii_encf on older ERPNext schemas."""
	if not _requires_dgii_payment_method(invoice):
		return
	if _has_field("Sales Invoice", "base_outstanding_amount"):
		return
	if _get_value(invoice, "base_outstanding_amount") is not None:
		return

	outstanding_amount = flt(_get_value(invoice, "outstanding_amount") or 0)
	conversion_rate = flt(_get_value(invoice, "conversion_rate") or 1)
	_set_value(invoice, "base_outstanding_amount", flt(outstanding_amount * conversion_rate))


def before_submit_sales_invoice(doc, method=None):
	"""Reapply mappings after ERPNext validation and immediately before posting."""
	apply_sales_invoice_payment_classifications(doc)
	_ensure_base_outstanding_amount_for_dgii(doc)