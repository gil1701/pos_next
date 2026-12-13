import frappe
from frappe import _
from frappe.utils import cint, flt


PAYMENT_REQUEST_PENDING_STATUSES = (
	"Draft",
	"Requested",
	"Initiated",
	"Partially Paid",
	"Payment Ordered",
)


def _payments_app_available():
	return (
		"payments" in frappe.get_installed_apps()
		and frappe.db.exists("DocType", "Payment Gateway")
		and frappe.db.exists("DocType", "Payment Gateway Account")
	)


def _get_pos_profile(pos_profile):
	if not pos_profile or not frappe.db.exists("POS Profile", pos_profile):
		frappe.throw(_("A valid POS Profile is required."))

	profile = frappe.get_cached_doc("POS Profile", pos_profile)
	if cint(profile.get("disabled")):
		frappe.throw(_("This POS Profile is disabled."))

	if frappe.session.user != "Administrator" and not frappe.db.exists(
		"POS Profile User", {"parent": pos_profile, "user": frappe.session.user}
	):
		frappe.throw(_("You are not allowed to use this POS Profile."))

	return profile


def _get_gateway_mode_of_payment(profile, payment_account):
	modes = frappe.get_all(
		"Mode of Payment Account",
		filters={"company": profile.company, "default_account": payment_account},
		fields=["parent"],
		limit=2,
	)
	mode_names = sorted({row.parent for row in modes if row.parent})
	if len(mode_names) != 1 or not cint(
		frappe.db.get_value("Mode of Payment", mode_names[0], "enabled")
	):
		frappe.throw(
			_(
				"Configure one enabled Mode of Payment with this company's gateway account before using online checkout."
			)
		)

	mode_of_payment = mode_names[0]
	if "dgii_encf" in frappe.get_installed_apps():
		from pos_next.api.dgii_payments import get_mode_of_payment_dgii_method

		if not get_mode_of_payment_dgii_method(mode_of_payment):
			frappe.throw(
				_("Configure a valid DGII payment classification on Mode of Payment {0}.").format(
					mode_of_payment
				)
			)

	return mode_of_payment


def _get_gateway_account(profile, gateway_account_name):
	if not _payments_app_available():
		frappe.throw(_("Install the Payments app to use online payment gateways."))

	account = frappe.db.get_value(
		"Payment Gateway Account",
		gateway_account_name,
		["payment_gateway", "company", "payment_account", "currency", "payment_channel"],
		as_dict=True,
	)
	if not account or not account.payment_gateway or account.company != profile.company:
		frappe.throw(_("The selected payment gateway is not configured for this company."))
	if account.payment_channel and account.payment_channel not in ("Email", "Other"):
		frappe.throw(_("The selected payment gateway does not provide an online payment link."))

	gateway = frappe.db.get_value(
		"Payment Gateway", account.payment_gateway, ["gateway", "gateway_controller"], as_dict=True
	)
	if not gateway or not gateway.gateway_controller:
		frappe.throw(_("The selected payment gateway is not configured or available."))

	payment_account = frappe.db.get_value(
		"Account",
		account.payment_account,
		["company", "account_currency", "account_type", "is_group", "disabled"],
		as_dict=True,
	)
	if (
		not payment_account
		or payment_account.company != profile.company
		or cint(payment_account.is_group)
		or cint(payment_account.disabled)
		or payment_account.account_type not in ("Bank", "Cash")
	):
		frappe.throw(_("The gateway must use an active Bank or Cash account for this company."))

	account_currency = payment_account.account_currency or frappe.db.get_value(
		"Company", profile.company, "default_currency"
	)
	if (account.currency and account.currency != profile.currency) or account_currency != profile.currency:
		frappe.throw(_("The gateway account currency must match the POS Profile currency."))
	mode_of_payment = _get_gateway_mode_of_payment(profile, account.payment_account)

	return frappe._dict(
		name=gateway_account_name,
		payment_gateway=account.payment_gateway,
		gateway_name=gateway.gateway or account.payment_gateway,
		payment_account=account.payment_account,
		company=account.company,
		currency=account_currency,
		mode_of_payment=mode_of_payment,
	)


def validate_pos_payment_gateway_account(pos_profile, gateway_account_name, company=None, currency=None):
	"""Validate a configured gateway against the cashier's POS Profile."""
	profile = _get_pos_profile(pos_profile)
	if company and company != profile.company:
		frappe.throw(_("The invoice company does not match the POS Profile."))
	if currency and currency != profile.currency:
		frappe.throw(_("The invoice currency does not match the POS Profile."))
	return _get_gateway_account(profile, gateway_account_name)


@frappe.whitelist()
def get_pos_payment_gateway_accounts(pos_profile):
	"""Return enabled, same-company and same-currency gateways for an online POS checkout."""
	profile = _get_pos_profile(pos_profile)
	if not _payments_app_available():
		return []

	accounts = frappe.get_all(
		"Payment Gateway Account",
		filters={"company": profile.company},
		fields=[
			"name",
			"payment_gateway",
			"company",
			"payment_account",
			"currency",
			"payment_channel",
		],
		order_by="name asc",
	)
	available = []
	for account in accounts:
		try:
			gateway = _get_gateway_account(profile, account.name)
			available.append(
				{
					"name": gateway.name,
					"payment_gateway": gateway.payment_gateway,
					"gateway_name": gateway.gateway_name,
					"payment_account": gateway.payment_account,
					"currency": gateway.currency,
					"mode_of_payment": gateway.mode_of_payment,
				}
			)
		except Exception:
			continue

	return available


def _payment_request_payload(payment_request, invoice):
	payment_url = payment_request.get("payment_url")
	if not payment_url:
		frappe.throw(_("The payment gateway did not return a payment link."))

	return {
		"name": payment_request.name,
		"status": payment_request.status,
		"payment_url": payment_url,
		"grand_total": flt(payment_request.get("grand_total")),
		"currency": payment_request.get("currency") or invoice.currency,
		"invoice_name": invoice.name,
		"invoice_outstanding": flt(invoice.outstanding_amount),
	}


def get_pos_payment_request_recipient(invoice):
	"""Resolve a payer email without falling back to the cashier account."""
	recipient = invoice.get("contact_email")
	if not recipient and invoice.customer:
		recipient = frappe.db.get_value("Customer", invoice.customer, "email_id")
	if not recipient:
		frappe.throw(_("A customer email is required for online gateway payments."))
	return recipient


def _ensure_payment_url(payment_request):
	"""Generate and persist a gateway URL only if this request has none yet."""
	if payment_request.get("payment_url"):
		return payment_request.get("payment_url")

	payment_url = payment_request.get_payment_url()
	if not payment_url:
		frappe.throw(_("The payment gateway did not return a payment link."))

	payment_request.db_set("payment_url", payment_url, update_modified=False)
	payment_request.set("payment_url", payment_url)
	return payment_url


@frappe.whitelist(methods=["POST"])
def create_pos_payment_request(invoice_name, payment_gateway_account):
	"""Create or return the native ERPNext Payment Request for a submitted POS invoice."""
	if not invoice_name or not payment_gateway_account:
		frappe.throw(_("An invoice and a payment gateway are required."))

	# Serialize duplicate clicks/retries for the same invoice before checking for an
	# already active request. The invoice remains an ordinary ERPNext receivable.
	frappe.db.sql(
		"SELECT `name` FROM `tabSales Invoice` WHERE `name` = %s FOR UPDATE", invoice_name
	)
	if not frappe.db.exists("Sales Invoice", invoice_name):
		frappe.throw(_("Sales Invoice {0} does not exist.").format(invoice_name))

	invoice = frappe.get_doc("Sales Invoice", invoice_name)
	if (
		cint(invoice.docstatus) != 1
		or not cint(invoice.is_pos)
		or cint(invoice.is_return)
		or cint(invoice.get("is_debit_note"))
		or not invoice.pos_profile
	):
		frappe.throw(_("Payment Requests are only available for submitted POS sales invoices."))

	profile = _get_pos_profile(invoice.pos_profile)
	gateway = _get_gateway_account(profile, payment_gateway_account)
	if invoice.company != profile.company or invoice.currency != profile.currency:
		frappe.throw(_("The invoice company and currency must match the POS Profile."))
	if flt(invoice.outstanding_amount) <= 0:
		frappe.throw(_("This invoice has no outstanding amount to collect."))
	if not invoice.customer:
		frappe.throw(_("A customer is required to create a Payment Request."))

	existing_requests = frappe.get_all(
		"Payment Request",
		filters={
			"reference_doctype": "Sales Invoice",
			"reference_name": invoice.name,
			"docstatus": ["<", 2],
			"status": ["in", PAYMENT_REQUEST_PENDING_STATUSES],
		},
		fields=["name", "status", "payment_gateway_account"],
		order_by="creation desc",
		limit=1,
	)
	if existing_requests:
		existing = existing_requests[0]
		if existing.payment_gateway_account != gateway.name:
			frappe.throw(
				_("A payment request is already in progress for this invoice. Complete or cancel it first.")
			)
		payment_request = frappe.get_doc("Payment Request", existing.name)
		if payment_request.docstatus == 0:
			payment_request.flags.ignore_permissions = True
			payment_request.submit()
		_ensure_payment_url(payment_request)
		invoice.reload()
		return _payment_request_payload(payment_request, invoice)

	from erpnext.accounts.doctype.payment_request.payment_request import make_payment_request

	# Use ERPNext's standard factory to validate the reference, create the gateway
	# URL, and submit through its normal Payment Request lifecycle. Notifications
	# remain disabled because the POS displays the link directly to the cashier.
	current_user = frappe.session.user
	recipient_email = get_pos_payment_request_recipient(invoice)
	try:
		frappe.set_user("Administrator")
		payment_request = make_payment_request(
			dt="Sales Invoice",
			dn=invoice.name,
			payment_gateway_account=gateway.name,
			mode_of_payment=gateway.mode_of_payment,
			recipient_id=recipient_email,
			mute_email=1,
			submit_doc=1,
			return_doc=1,
		)
	finally:
		frappe.set_user(current_user)

	if isinstance(payment_request, str):
		payment_request = frappe.get_doc("Payment Request", payment_request)
	if not payment_request or not payment_request.name:
		frappe.throw(_("ERPNext did not return a Payment Request."))
	_ensure_payment_url(payment_request)
	invoice.reload()
	return _payment_request_payload(payment_request, invoice)


@frappe.whitelist(methods=["POST"])
def get_pos_payment_request_status(payment_request_name):
	"""Return safe status fields only when the request belongs to an accessible POS invoice."""
	if not payment_request_name or not frappe.db.exists("Payment Request", payment_request_name):
		frappe.throw(_("Payment Request does not exist."))

	payment_request = frappe.get_doc("Payment Request", payment_request_name)
	if payment_request.reference_doctype != "Sales Invoice":
		frappe.throw(_("This is not a POS Sales Invoice Payment Request."))

	invoice = frappe.get_doc("Sales Invoice", payment_request.reference_name)
	if not cint(invoice.is_pos) or not invoice.pos_profile:
		frappe.throw(_("This is not a POS Sales Invoice Payment Request."))
	_get_pos_profile(invoice.pos_profile)
	invoice.reload()
	return _payment_request_payload(payment_request, invoice)