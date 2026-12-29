"""Compatibility adapters to dgii_encf's public payment integration API."""

from pos_next.api.dgii import _get_ecf_api


def _requires_dgii_payment_method(invoice):
	api = _get_ecf_api()
	return bool(api and api.requires_dgii_payment_classification(invoice))


def get_mode_of_payment_dgii_method(mode_of_payment):
	"""Return the explicitly configured DGII classification for a payment mode."""
	api = _get_ecf_api()
	return api.get_dgii_payment_method_for_pos(mode_of_payment) if api else None


def apply_sales_invoice_payment_classifications(invoice):
	"""Compatibility adapter to the centralized source-invoice mapper."""
	api = _get_ecf_api()
	return api.prepare_sales_invoice_payment_classifications(invoice) if api else None


def apply_payment_entry_classification(payment_entry, invoice):
	"""Validate the Mode of Payment mapping for a later fiscal collection.

	DGII reports resolve later collections from Mode of Payment; do not create or
	depend on a separate Payment Entry classification snapshot.
	"""
	api = _get_ecf_api()
	return api.validate_pos_payment_entry_classification(payment_entry, invoice) if api else None


def _ensure_base_outstanding_amount_for_dgii(invoice):
	api = _get_ecf_api()
	return api.ensure_pos_sales_invoice_base_outstanding(invoice) if api else None


def _get_ecf_native_withholding_amount(invoice):
	api = _get_ecf_api()
	return api.get_pos_sales_invoice_native_withholding_amount(invoice) if api else 0


def _reconcile_pos_ecf_outstanding_amount(invoice):
	api = _get_ecf_api()
	return api.reconcile_pos_sales_invoice_outstanding(invoice) if api else None


def reconcile_pos_ecf_outstanding_after_submit(invoice):
	api = _get_ecf_api()
	return api.reconcile_pos_sales_invoice_after_submit(invoice) if api else None


def before_submit_sales_invoice(doc, method=None):
	"""Recheck POSNext's local e-CF switch; dgii_encf owns fiscal validation."""
	if not doc.get("is_pos") or not str(doc.get("dgii_ecf_type") or "").strip():
		return
	from pos_next.api.dgii import is_pos_ecf_enabled

	if not is_pos_ecf_enabled(doc.get("pos_profile"), company=doc.get("company")):
		import frappe
		from frappe import _

		frappe.throw(_("Electronic invoicing is disabled for this POS Profile or company."))