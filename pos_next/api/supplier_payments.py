"""POS payments against submitted Purchase Invoices."""

import frappe
from frappe import _
from frappe.utils import cint, cstr, flt

from pos_next.api.expenses import (
	_is_payment_admin,
	_require_payment_admin,
	_shift_posting_date,
	validate_mode_of_payment,
	validate_open_shift,
)

POS_SUPPLIER_PAYMENT_FIELDS = (
	"posa_is_pos_supplier_payment",
	"posa_pos_opening_shift",
	"posa_pos_profile",
	"posa_supplier_invoice",
	"posa_pos_supplier_payment_id",
)


@frappe.whitelist()
def get_supplier_payment_dialog_data(pos_profile, pos_opening_shift, txt=None):
	"""Return cash methods and outstanding company-currency supplier invoices."""
	shift = _validate_pos_supplier_payment_context(pos_profile, pos_opening_shift)
	from pos_next.api.expenses import get_cash_payment_methods

	payment_methods = get_cash_payment_methods(pos_profile)
	if not payment_methods:
		frappe.throw(_("No cash payment methods are configured for this POS Profile"))

	return {
		"purchase_invoices": get_open_purchase_invoices_for_shift(shift, txt=txt),
		"payment_methods": payment_methods,
		"can_manage_payments": _is_payment_admin(),
		"company_currency": frappe.get_cached_value("Company", shift.company, "default_currency"),
	}


@frappe.whitelist()
def search_open_purchase_invoices(pos_profile, pos_opening_shift, txt=None):
	"""Search eligible Purchase Invoices without bypassing ERPNext read permissions."""
	shift = _validate_pos_supplier_payment_context(pos_profile, pos_opening_shift)
	return get_open_purchase_invoices_for_shift(shift, txt=txt)


@frappe.whitelist()
def create_supplier_payment(
	pos_profile,
	pos_opening_shift,
	purchase_invoice,
	amount,
	mode_of_payment,
	request_id,
	remarks=None,
	admin_operation=0,
):
	"""Create and submit an ERPNext Payment Entry from the active POS cash drawer.

	The invoice and cash account must use the company currency. The Payment Entry
	settles Accounts Payable and credits the configured Cash account; it is not a
	Journal Entry expense and does not create a duplicate cash movement.
	"""
	request_id = cstr(request_id).strip()
	purchase_invoice = cstr(purchase_invoice).strip()
	remarks = (remarks or "").strip()
	if not request_id or len(request_id) > 140:
		frappe.throw(_("A valid payment request ID is required"))
	if not purchase_invoice:
		frappe.throw(_("Purchase Invoice is required"))

	admin_operation = cint(admin_operation)
	if admin_operation:
		_require_payment_admin()
	shift = _validate_pos_supplier_payment_context(
		pos_profile, pos_opening_shift, allow_admin=bool(admin_operation)
	)
	_require_supplier_payment_fields()
	frappe.db.get_value("POS Opening Shift", pos_opening_shift, "name", for_update=True)
	shift = validate_open_shift(pos_opening_shift, pos_profile, allow_admin=bool(admin_operation))

	if existing := _get_idempotent_payment(request_id):
		return _return_existing_payment(
			existing,
			purchase_invoice=purchase_invoice,
			pos_opening_shift=pos_opening_shift,
			pos_profile=pos_profile,
			amount=amount,
			mode_of_payment=mode_of_payment,
		)

	frappe.db.get_value("Purchase Invoice", purchase_invoice, "name", for_update=True)
	if not frappe.has_permission("Purchase Invoice", ptype="read"):
		frappe.throw(_("You need read permission on Purchase Invoice to pay supplier bills from POS"))

	invoice = frappe.get_doc("Purchase Invoice", purchase_invoice)
	invoice.check_permission("read")
	if invoice.docstatus != 1 or cint(invoice.is_return):
		frappe.throw(_("Only submitted, non-return Purchase Invoices can be paid from POS"))
	if invoice.company != shift.company:
		frappe.throw(_("Purchase Invoice must belong to the company of the active POS shift"))

	company_currency = frappe.get_cached_value("Company", shift.company, "default_currency")
	if invoice.currency != company_currency:
		frappe.throw(
			_("POS supplier payments currently require a Purchase Invoice in company currency ({0})").format(
				company_currency
			)
		)

	precision = frappe.get_precision("Purchase Invoice", "outstanding_amount") or 2
	amount = _validate_supplier_payment_amount(amount, invoice.outstanding_amount, precision)
	payment_account = validate_mode_of_payment(mode_of_payment, pos_profile, shift.company)
	_validate_cash_account_currency(payment_account, shift.company, company_currency)

	from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry

	posting_date = _shift_posting_date(shift.period_start_date)
	payment_entry = get_payment_entry(
		"Purchase Invoice",
		purchase_invoice,
		party_amount=amount,
		bank_account=payment_account,
		payment_type="Pay",
		reference_date=posting_date,
	)
	_validate_generated_payment_entry(payment_entry, invoice, amount, company_currency, precision)
	_set_supplier_payment_references(payment_entry, invoice, amount, precision)
	payment_entry.mode_of_payment = mode_of_payment
	payment_entry.paid_from = payment_account
	payment_entry.payment_type = "Pay"
	payment_entry.posting_date = posting_date
	payment_entry.reference_date = posting_date
	payment_entry.remarks = _supplier_payment_remark(
		purchase_invoice, pos_profile, pos_opening_shift, remarks
	)
	from pos_next.api.dgii_payments import apply_payment_entry_classification

	apply_payment_entry_classification(payment_entry, invoice)
	payment_entry.update(
		{
			"posa_is_pos_supplier_payment": 1,
			"posa_pos_opening_shift": pos_opening_shift,
			"posa_pos_profile": pos_profile,
			"posa_supplier_invoice": purchase_invoice,
			"posa_pos_supplier_payment_id": request_id,
		}
	)
	payment_entry.insert()
	payment_entry.submit()

	return {
		"payment_entry": payment_entry.name,
		"purchase_invoice": purchase_invoice,
		"amount": flt(payment_entry.paid_amount),
		"mode_of_payment": mode_of_payment,
		"message": _("Supplier payment {0} posted against {1}").format(
			payment_entry.name, purchase_invoice
		),
	}


@frappe.whitelist()
def cancel_supplier_payment(payment_entry, pos_profile, pos_opening_shift):
	"""Cancel a POS Next supplier payment without deleting its accounting history."""
	_require_payment_admin()
	shift = _validate_pos_supplier_payment_context(pos_profile, pos_opening_shift, allow_admin=True)
	_require_supplier_payment_fields()
	frappe.db.get_value("Payment Entry", payment_entry, "name", for_update=True)
	entry = frappe.get_doc("Payment Entry", payment_entry)
	if (
		entry.docstatus != 1
		or not cint(entry.get("posa_is_pos_supplier_payment"))
		or entry.get("posa_pos_opening_shift") != pos_opening_shift
		or entry.get("posa_pos_profile") != pos_profile
		or entry.company != shift.company
		or entry.payment_type != "Pay"
		or entry.party_type != "Supplier"
	):
		frappe.throw(_("Only submitted POS Next supplier payments for this shift can be cancelled"))

	entry.flags.ignore_permissions = True
	entry.cancel()
	return {
		"payment_entry": payment_entry,
		"message": _("Supplier payment {0} cancelled; accounting history was preserved").format(
			payment_entry
		),
	}


@frappe.whitelist()
def edit_supplier_payment(
	payment_entry,
	pos_profile,
	pos_opening_shift,
	amount,
	mode_of_payment,
	remarks=None,
):
	"""Replace a POS supplier payment and retain both entries for audit."""
	_require_payment_admin()
	shift = _validate_pos_supplier_payment_context(pos_profile, pos_opening_shift, allow_admin=True)
	_require_supplier_payment_fields()
	frappe.db.get_value("Payment Entry", payment_entry, "name", for_update=True)
	original = frappe.get_doc("Payment Entry", payment_entry)
	if (
		original.docstatus != 1
		or not cint(original.get("posa_is_pos_supplier_payment"))
		or original.get("posa_pos_opening_shift") != pos_opening_shift
		or original.get("posa_pos_profile") != pos_profile
		or original.company != shift.company
		or original.payment_type != "Pay"
		or original.party_type != "Supplier"
	):
		frappe.throw(_("Only submitted POS Next supplier payments for this shift can be edited"))

	purchase_invoice = original.get("posa_supplier_invoice")
	if not purchase_invoice:
		frappe.throw(_("The supplier payment is missing its Purchase Invoice reference"))
	cancel_supplier_payment(payment_entry, pos_profile, pos_opening_shift)
	result = create_supplier_payment(
		pos_profile=pos_profile,
		pos_opening_shift=pos_opening_shift,
		purchase_invoice=purchase_invoice,
		amount=amount,
		mode_of_payment=mode_of_payment,
		request_id=f"edit-{payment_entry}-{frappe.generate_hash(length=12)}",
		remarks="[POS Next correction replacing {0}] {1}".format(
			payment_entry, (remarks or "").strip()
		),
		admin_operation=1,
	)
	result["cancelled_payment_entry"] = payment_entry
	result["message"] = _("Payment {0} was cancelled and replaced by {1}").format(
		payment_entry, result["payment_entry"]
	)
	return result


def _supplier_payment_remark(purchase_invoice, pos_profile, pos_opening_shift, remarks=None):
	"""Keep a stable, searchable POS Next audit reference in the Payment Entry remarks."""
	reference = (
		f"POS NEXT SUPPLIER PAYMENT | Purchase Invoice: {purchase_invoice} "
		f"| POS Profile: {pos_profile} | POS Opening Shift: {pos_opening_shift}"
	)
	remarks = (remarks or "").strip()
	return f"{reference}\n{remarks}" if remarks else reference


def _validate_pos_supplier_payment_context(pos_profile, pos_opening_shift, allow_admin=False):
	_validate_supplier_payments_enabled(pos_profile)
	shift = validate_open_shift(pos_opening_shift, pos_profile, allow_admin=allow_admin)
	if not frappe.has_permission("Purchase Invoice", ptype="read"):
		frappe.throw(_("You need read permission on Purchase Invoice to pay supplier bills from POS"))
	return shift


def _validate_supplier_payments_enabled(pos_profile):
	if not frappe.db.has_column("POS Settings", "allow_supplier_payments"):
		frappe.throw(
			_("Supplier payment settings are not installed. Run bench migrate before using this feature.")
		)
	settings_name = frappe.db.get_value("POS Settings", {"pos_profile": pos_profile}, "name")
	enabled = frappe.db.get_value("POS Settings", settings_name, "allow_supplier_payments") if settings_name else 0
	if not cint(enabled):
		frappe.throw(_("Supplier payments are disabled for POS Profile {0}").format(pos_profile))


def get_open_purchase_invoices_for_shift(shift, txt=None):
	company_currency = frappe.get_cached_value("Company", shift.company, "default_currency")
	filters = {
		"company": shift.company,
		"docstatus": 1,
		"is_return": 0,
		"currency": company_currency,
		"outstanding_amount": [">", 0],
	}
	search = (txt or "").strip()
	or_filters = None
	if search:
		pattern = f"%{search}%"
		or_filters = [
			["Purchase Invoice", "name", "like", pattern],
			["Purchase Invoice", "supplier", "like", pattern],
			["Purchase Invoice", "supplier_name", "like", pattern],
		]

	return frappe.get_list(
		"Purchase Invoice",
		filters=filters,
		or_filters=or_filters,
		fields=["name", "supplier", "supplier_name", "posting_date", "currency", "grand_total", "outstanding_amount"],
		order_by="posting_date desc, name desc",
		page_length=50,
	)


def _require_supplier_payment_fields():
	missing = [fieldname for fieldname in POS_SUPPLIER_PAYMENT_FIELDS if not frappe.db.has_column("Payment Entry", fieldname)]
	if missing:
		frappe.throw(
			_("POS supplier payment fields are not installed. Run bench migrate before using this feature.")
		)


def _get_idempotent_payment(request_id):
	return frappe.db.get_value(
		"Payment Entry",
		{"posa_pos_supplier_payment_id": request_id},
		[
			"name",
			"docstatus",
			"posa_pos_opening_shift",
			"posa_pos_profile",
			"posa_supplier_invoice",
			"paid_amount",
			"mode_of_payment",
		],
		as_dict=True,
	)


def _return_existing_payment(
	existing, *, purchase_invoice, pos_opening_shift, pos_profile, amount, mode_of_payment
):
	if (
		existing.posa_pos_opening_shift != pos_opening_shift
		or existing.posa_pos_profile != pos_profile
		or existing.posa_supplier_invoice != purchase_invoice
		or flt(existing.paid_amount) != flt(amount)
		or existing.mode_of_payment != mode_of_payment
	):
		frappe.throw(_("This payment request ID has already been used for a different payment"))
	if existing.docstatus != 1:
		frappe.throw(_("This payment request ID is already linked to a non-submitted Payment Entry"))
	return {
		"payment_entry": existing.name,
		"purchase_invoice": purchase_invoice,
		"amount": flt(existing.paid_amount),
		"mode_of_payment": existing.mode_of_payment,
		"message": _("Supplier payment {0} was already posted").format(existing.name),
		"already_posted": True,
	}


def _validate_supplier_payment_amount(amount, outstanding, precision=2):
	amount = flt(amount, precision)
	outstanding = flt(outstanding, precision)
	if amount <= 0:
		frappe.throw(_("Payment amount must be greater than zero"))
	if amount > outstanding:
		frappe.throw(_("Payment amount cannot exceed the outstanding balance of {0}").format(outstanding))
	return amount


def _validate_cash_account_currency(account, company, company_currency):
	account_data = frappe.db.get_value(
		"Account", account, ["company", "account_currency", "account_type", "is_group", "disabled"], as_dict=True
	)
	if not account_data or account_data.company != company:
		frappe.throw(_("The selected cash account must belong to company {0}").format(company))
	if account_data.disabled or account_data.is_group or account_data.account_type != "Cash":
		frappe.throw(_("The selected Mode of Payment must use an active Cash ledger account"))
	if account_data.account_currency and account_data.account_currency != company_currency:
		frappe.throw(_("The selected cash account must use company currency ({0})").format(company_currency))


def _set_supplier_payment_references(payment_entry, invoice, amount, precision):
	references = [
		row
		for row in payment_entry.get("references", [])
		if row.reference_doctype == "Purchase Invoice" and row.reference_name == invoice.name
	]
	if not references or len(references) != len(payment_entry.get("references", [])):
		frappe.throw(_("ERPNext did not create references for the selected Purchase Invoice"))

	remaining = flt(amount, precision)
	total_amount = flt(invoice.base_rounded_total or invoice.base_grand_total, precision)
	outstanding = flt(invoice.outstanding_amount, precision)
	for reference in references:
		capacity = reference.get("payment_term_outstanding")
		if not reference.get("payment_term") or capacity in (None, ""):
			capacity = outstanding
		capacity = max(0, flt(capacity, precision))
		allocated = min(remaining, capacity)
		reference.total_amount = total_amount
		reference.outstanding_amount = outstanding
		reference.allocated_amount = allocated
		remaining = flt(remaining - allocated, precision)

	if remaining > 0:
		frappe.throw(_("Payment amount could not be allocated to the Purchase Invoice payment terms"))


def _validate_generated_payment_entry(payment_entry, invoice, amount, company_currency, precision):
	paid_from_currency = payment_entry.get("paid_from_account_currency")
	party_currency = payment_entry.get("paid_to_account_currency")
	if paid_from_currency and paid_from_currency != company_currency:
		frappe.throw(_("ERPNext selected a cash account outside company currency"))
	if party_currency and party_currency != invoice.currency:
		frappe.throw(_("ERPNext selected a payable account in a different currency from the Purchase Invoice"))
	if flt(payment_entry.paid_amount, precision) != flt(amount, precision):
		frappe.throw(_("ERPNext calculated a cash amount different from the requested supplier payment"))
	received_amount = payment_entry.get("received_amount")
	if received_amount not in (None, "") and flt(received_amount, precision) != flt(amount, precision):
		frappe.throw(_("ERPNext calculated a party amount different from the requested supplier payment"))


def get_pos_supplier_payments(pos_opening_shift):
	"""Return submitted supplier payments linked to this shift for reconciliation."""
	if not pos_opening_shift or not frappe.db.has_column("Payment Entry", "posa_is_pos_supplier_payment"):
		return []

	entries = frappe.get_all(
		"Payment Entry",
		filters={
			"docstatus": 1,
			"payment_type": "Pay",
			"party_type": "Supplier",
			"posa_is_pos_supplier_payment": 1,
			"posa_pos_opening_shift": pos_opening_shift,
		},
		fields=[
			"name",
			"posting_date",
			"creation",
			"party",
			"paid_amount",
			"mode_of_payment",
			"posa_supplier_invoice",
			"remarks",
			"owner",
		],
		order_by="creation asc",
		ignore_permissions=True,
	)
	return [
		frappe._dict(
			{
				"payment_entry": entry.name,
				"posting_date": entry.posting_date,
				"creation": entry.creation,
				"purchase_invoice": entry.posa_supplier_invoice,
				"supplier": entry.party,
				"amount": flt(entry.paid_amount),
				"mode_of_payment": entry.mode_of_payment,
				"remarks": entry.remarks,
				"cashier": entry.owner,
			}
		)
		for entry in entries
	]


@frappe.whitelist()
def get_supplier_payments_for_shift(pos_profile, pos_opening_shift):
	"""Return submitted POS supplier payments and totals for the active shift."""
	shift = _validate_pos_supplier_payment_context(pos_profile, pos_opening_shift, allow_admin=True)
	payments = get_pos_supplier_payments(pos_opening_shift)
	precision = frappe.get_precision("Payment Entry", "paid_amount") or 2
	from pos_next.api.expenses import get_cash_payment_methods

	return {
		"payments": payments,
		"count": len(payments),
		"total": flt(sum(payment.amount for payment in payments), precision),
		"payment_methods": get_cash_payment_methods(pos_profile),
		"can_manage_payments": _is_payment_admin(),
		"company_currency": frappe.get_cached_value("Company", shift.company, "default_currency"),
	}