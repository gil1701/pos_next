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


def _get_ecf_native_withholding_amount(invoice):
	from dgii_encf.dgii_encf.doctype.ecf_sequence.tax_integration import (
		native_withholding_deduction_totals,
	)

	totals = native_withholding_deduction_totals(
		_get_value(invoice, "taxes") or [],
		flt(_get_value(invoice, "conversion_rate") or 1),
	)
	return flt(totals.get("amount"))


def _reconcile_pos_ecf_outstanding_amount(invoice):
	"""Refresh a fiscal POS balance after final taxes and payments are recalculated."""
	if (
		not _requires_dgii_payment_method(invoice)
		or flt(_get_value(invoice, "is_pos")) != 1
		or flt(_get_value(invoice, "is_return"))
	):
		return

	# Write-offs and advances are not represented as payment forms by the e-CF
	# generator; leave those invoices to their existing accounting validation.
	if (
		flt(_get_value(invoice, "write_off_amount"))
		or flt(_get_value(invoice, "advance_paid"))
		or flt(_get_value(invoice, "total_advance"))
	):
		return

	grand_total = flt(_get_value(invoice, "grand_total"))
	paid_amount = sum(
		max(flt(_get_value(payment, "amount")), 0)
		for payment in (_get_value(invoice, "payments") or [])
	)
	withholding_amount = _get_ecf_native_withholding_amount(invoice)

	try:
		precision = invoice.precision("outstanding_amount")
	except (AttributeError, TypeError):
		precision = 2
	precision = int(precision or 2)
	expected_outstanding = flt(grand_total - paid_amount - withholding_amount, precision)
	if expected_outstanding < 0:
		return

	current_outstanding = flt(_get_value(invoice, "outstanding_amount"))
	if abs(current_outstanding - expected_outstanding) <= 0.02:
		return

	_set_value(invoice, "outstanding_amount", expected_outstanding)
	conversion_rate = flt(_get_value(invoice, "conversion_rate") or 1)
	_set_value(invoice, "base_outstanding_amount", flt(expected_outstanding * conversion_rate))


def reconcile_pos_ecf_outstanding_after_submit(invoice):
	"""Persist the final balance after ERPNext posts GL entries, before e-CF generation."""
	_reconcile_pos_ecf_outstanding_amount(invoice)
	current_outstanding = flt(_get_value(invoice, "outstanding_amount"))
	if (
		_requires_dgii_payment_method(invoice)
		and flt(_get_value(invoice, "is_pos")) == 1
		and not flt(_get_value(invoice, "is_return"))
		and not flt(_get_value(invoice, "write_off_amount"))
		and not flt(_get_value(invoice, "advance_paid"))
		and not flt(_get_value(invoice, "total_advance"))
	):
		db_set = getattr(invoice, "db_set", None)
		if callable(db_set):
			db_set("outstanding_amount", current_outstanding, update_modified=False)
		set_status = getattr(invoice, "set_status", None)
		if callable(set_status):
			set_status(update=True, update_modified=False)
	_ensure_base_outstanding_amount_for_dgii(invoice)


def before_submit_sales_invoice(doc, method=None):
	"""Reapply mappings after ERPNext validation and immediately before posting."""
	apply_sales_invoice_payment_classifications(doc)
	_reconcile_pos_ecf_outstanding_amount(doc)
	_ensure_base_outstanding_amount_for_dgii(doc)