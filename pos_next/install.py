"""
Installation and Migration hooks for POS Next

This module relies on Frappe's fixture system for:
- Roles (role.json)

POS role permissions are synchronized explicitly so custom permissions retain
the standard permission matrix for each affected ERPNext DocType.
The app-owned print formats are explicitly reloaded during install/migrate.
This module also handles post-fixture tasks like setting defaults and clearing cache.
"""

import json
import logging
from pathlib import Path

import frappe

from pos_next.permission_sync import sync_permission_matrix
from pos_next.install_guard import is_legacy_erpnext_pos_settings
from pos_next.eod_print_format import strip_eod_report_branding
from pos_next.branding import ensure_encrypted_signature

# Configure logger
logger = logging.getLogger(__name__)
PRINT_FORMATS = ("pos_next_eod_report", "pos_next_receipt")


def after_install():
	"""Hook that runs after app installation"""
	try:
		log_message("POS Next: Running post-install setup", level="info")
		ensure_ecf_dependency_setting()
		ensure_customer_dgii_fields()
		ensure_pos_supplier_payment_fields()
		ensure_dgii_registry_sync_defaults()
		ensure_brainwise_branding_signature()

		# Load the app-owned print formats before assigning them to POS Profiles.
		sync_print_formats()

		# Setup default print format for POS Profiles
		setup_default_print_format()

		# Clear cache to ensure changes take effect
		frappe.clear_cache()
		if frappe.db.exists("DocType", "POS DGII Registry") and frappe.db.get_single_value(
			"POS DGII Registry", "automatic_updates"
		):
			frappe.enqueue(
				"pos_next.dgii_registry_sync.schedule_dgii_registry_update",
				queue="long",
				enqueue_after_commit=True,
				job_id="pos_next_dgii_registry_schedule",
				deduplicate=True,
			)
		frappe.db.commit()

		log_message("POS Next: Installation completed successfully", level="success")
	except Exception as e:
		frappe.db.rollback()
		frappe.log_error(title="POS Next Installation Error", message=frappe.get_traceback())
		log_message(f"POS Next: Installation error - {e!s}", level="error")
		raise


def after_sync():
	"""Apply POS permissions after Frappe has imported app fixtures."""
	sync_permission_matrix()
	ensure_ecf_dependency_setting()
	ensure_pos_supplier_payment_fields()
	ensure_brainwise_branding_signature()
	frappe.clear_cache()


def after_migrate():
	"""Hook that runs after bench migrate"""
	try:
		# Reclaim POS Settings if ERPNext re-imported its Single on top of ours.
		# Must run in after_migrate (not as a one-shot patch) because ERPNext's
		# doctype sync runs after pos_next's and would overwrite anything we did
		# during pre/post-model-sync.
		reclaim_pos_settings_doctype(quiet=True)
		sync_permission_matrix()
		ensure_ecf_dependency_setting()
		ensure_customer_dgii_fields()
		ensure_pos_supplier_payment_fields()
		ensure_dgii_registry_sync_defaults()
		ensure_brainwise_branding_signature()
		sync_print_formats()

		# Setup default print format
		setup_default_print_format(quiet=True)

		# Clear cache
		frappe.clear_cache()
		frappe.enqueue(
			"pos_next.dgii_registry_sync.schedule_dgii_registry_update",
			queue="long",
			enqueue_after_commit=True,
			job_id="pos_next_dgii_registry_schedule",
			deduplicate=True,
		)
		frappe.db.commit()

		log_message("POS Next: Migration completed successfully", level="success")
	except Exception as e:
		frappe.db.rollback()
		frappe.log_error(title="POS Next Migration Error", message=frappe.get_traceback())
		log_message(f"POS Next: Migration error - {e!s}", level="error")
		raise


def ensure_brainwise_branding_signature():
	"""Initialize the BrainWise Branding singleton signature when needed."""
	if not frappe.db.exists("DocType", "BrainWise Branding"):
		return

	ensure_encrypted_signature(frappe.get_single("BrainWise Branding"))


def ensure_ecf_dependency_setting():
	"""Pause e-CF on POS profiles when its required integration app is absent."""
	if "dgii_encf" in frappe.get_installed_apps() or not frappe.db.table_exists("POS Settings"):
		return 0

	meta = frappe.get_meta("POS Settings")
	if not meta.has_field("enable_electronic_invoicing"):
		return 0

	settings_names = frappe.get_all(
		"POS Settings",
		filters={"enable_electronic_invoicing": 1},
		pluck="name",
	)
	for name in settings_names:
		frappe.db.set_value(
			"POS Settings", name, "enable_electronic_invoicing", 0, update_modified=False
		)
	if settings_names:
		logger.info(
			"POS Next paused electronic invoicing on %s POS profile(s): dgii_encf is not installed",
			len(settings_names),
		)
	return len(settings_names)


def ensure_dgii_registry_sync_defaults():
	"""Persist the initial automatic-update setting for the Single registry DocType."""
	if not frappe.db.exists("DocType", "POS DGII Registry"):
		return
	stored_fields = set(
		frappe.db.sql(
			"SELECT field FROM tabSingles WHERE doctype = %s",
			("POS DGII Registry",),
			pluck=True,
		)
	)
	if "automatic_updates" not in stored_fields:
		frappe.db.set_single_value("POS DGII Registry", "automatic_updates", 1)
	if "download_status" not in stored_fields:
		frappe.db.set_single_value("POS DGII Registry", "download_status", "Not started")


def ensure_customer_dgii_fields():
	"""Create optional Customer fields that retain the DGII registry details."""
	if not frappe.db.exists("DocType", "Customer"):
		return
	from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

	create_custom_fields(
		{
			"Customer": [
				{
					"fieldname": "custom_dgii_trade_name",
					"fieldtype": "Data",
					"label": "DGII Trade Name",
					"insert_after": "tax_id",
					"read_only": 1,
					"no_copy": 1,
				},
				{
					"fieldname": "custom_dgii_taxpayer_status",
					"fieldtype": "Data",
					"label": "DGII Taxpayer Status",
					"insert_after": "custom_dgii_trade_name",
					"read_only": 1,
					"no_copy": 1,
				},
				{
					"fieldname": "custom_dgii_economic_activity",
					"fieldtype": "Small Text",
					"label": "DGII Economic Activity",
					"insert_after": "custom_dgii_taxpayer_status",
					"read_only": 1,
					"no_copy": 1,
				},
				{
					"fieldname": "custom_dgii_tax_regime",
					"fieldtype": "Data",
					"label": "DGII Tax Regime",
					"insert_after": "custom_dgii_economic_activity",
					"read_only": 1,
					"no_copy": 1,
				},
				{
					"fieldname": "custom_dgii_business_start_date",
					"fieldtype": "Data",
					"label": "DGII Business Start Date",
					"insert_after": "custom_dgii_tax_regime",
					"read_only": 1,
					"no_copy": 1,
				},
			],
		},
		update=True,
	)


def ensure_pos_supplier_payment_fields():
	"""Add traceability fields to Payment Entry for POS cash payments to suppliers."""
	if not frappe.db.exists("DocType", "Payment Entry"):
		return

	from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

	create_custom_fields(
		{
			"Payment Entry": [
				{
					"fieldname": "posa_pos_supplier_payment_section",
					"fieldtype": "Section Break",
					"label": "POS Next Audit Trail",
					"insert_after": "mode_of_payment",
					"collapsible": 1,
					"module": "POS Next",
				},
				{
					"fieldname": "posa_is_pos_supplier_payment",
					"fieldtype": "Check",
					"label": "Paid through POS Next",
					"default": "0",
					"read_only": 1,
					"hidden": 0,
					"no_copy": 1,
					"insert_after": "posa_pos_supplier_payment_section",
					"module": "POS Next",
				},
				{
					"fieldname": "posa_pos_opening_shift",
					"fieldtype": "Link",
					"label": "POS Opening Shift",
					"options": "POS Opening Shift",
					"read_only": 1,
					"hidden": 0,
					"no_copy": 1,
					"insert_after": "posa_is_pos_supplier_payment",
					"module": "POS Next",
				},
				{
					"fieldname": "posa_pos_profile",
					"fieldtype": "Link",
					"label": "POS Profile",
					"options": "POS Profile",
					"read_only": 1,
					"hidden": 0,
					"no_copy": 1,
					"insert_after": "posa_pos_opening_shift",
					"module": "POS Next",
				},
				{
					"fieldname": "posa_supplier_invoice",
					"fieldtype": "Link",
					"label": "POS Supplier Invoice",
					"options": "Purchase Invoice",
					"read_only": 1,
					"hidden": 0,
					"no_copy": 1,
					"insert_after": "posa_pos_profile",
					"module": "POS Next",
				},
				{
					"fieldname": "posa_pos_supplier_payment_id",
					"fieldtype": "Data",
					"label": "POS Supplier Payment Request ID",
					"unique": 1,
					"read_only": 1,
					"hidden": 1,
					"no_copy": 1,
					"insert_after": "posa_supplier_invoice",
					"module": "POS Next",
				},
			],
		},
		update=True,
	)


def sync_print_formats():
	"""Reload and explicitly copy app-owned print HTML into the site records."""
	print_format_root = Path(__file__).parent / "pos_next" / "print_format"
	for print_format in PRINT_FORMATS:
		frappe.reload_doc("pos_next", "print_format", print_format, force=True)
		format_path = print_format_root / print_format / f"{print_format}.json"
		format_data = json.loads(format_path.read_text(encoding="utf-8"))
		html = format_data["html"]
		if print_format == "pos_next_eod_report":
			html = strip_eod_report_branding(html)
		if print_format == "pos_next_receipt":
			receipt_details_path = format_path.with_name("ecf_details.html")
			receipt_issuer_path = format_path.with_name("ecf_issuer.html")
			receipt_qr_path = format_path.with_name("ecf_qr.html")
			receipt_taxes_path = format_path.with_name("tax_breakdown.html")
			receipt_item_code_path = format_path.with_name("item_code.html")
			receipt_item_taxes_path = format_path.with_name("item_taxes.html")
			html = _inject_receipt_ecf_details(
				html,
				receipt_details_path.read_text(encoding="utf-8"),
				receipt_qr_path.read_text(encoding="utf-8"),
				receipt_issuer_path.read_text(encoding="utf-8"),
				receipt_taxes_path.read_text(encoding="utf-8"),
				receipt_item_code_path.read_text(encoding="utf-8"),
				receipt_item_taxes_path.read_text(encoding="utf-8"),
			)
		frappe.db.set_value(
			"Print Format",
			format_data["name"],
			"html",
			html,
			update_modified=False,
		)


def _inject_receipt_ecf_details(
	html,
	receipt_details,
	receipt_qr=None,
	receipt_issuer=None,
	receipt_taxes=None,
	receipt_item_code=None,
	receipt_item_taxes=None,
):
	"""Inject conditional e-CF details, item taxes, tax breakdown, item codes and QR."""
	html = _inject_receipt_print_title(html)
	html = html.replace(
		'<div style="font-size: 8px; color: #888;">Desarrollado por POS Next</div>',
		"",
	)
	credit_note_flag = "_pos_next_credit_note = doc.is_return and (doc.dgii_ecf_type|string) == '34'"
	if credit_note_flag not in html:
		html = "{%- set " + credit_note_flag + " -%}\n" + html
	if receipt_item_taxes and "/* POS Next aligned receipt columns */" not in html:
		style_end = html.find("</style>")
		if style_end < 0:
			raise ValueError("POS Next Receipt is missing its expected style section")
		aligned_columns = """\n<style>
	/* POS Next aligned receipt columns */
	.row > span { display: table-cell; vertical-align: middle; }
	.row.item-details > span:first-child { width: 48%; text-align: left; }
	.row.item-details > span:nth-child(2) { width: 22%; text-align: right; white-space: nowrap; }
	.row.item-details > span:nth-child(3) { width: 30%; padding-left: 12px; text-align: right; white-space: nowrap; }
	.row.subtotal-row > span:first-child { width: 40%; text-align: left; }
	.row.subtotal-row > span:nth-child(2) { width: 30%; text-align: right; white-space: nowrap; }
	.row.subtotal-row > span:nth-child(3) { width: 30%; text-align: right; white-space: nowrap; }
</style>\n"""
		html = (
			html[: style_end + len("</style>")]
			+ aligned_columns
			+ html[style_end + len("</style>") :]
		)

	positive_tax_total_condition = (
		"{%- if doc.total_taxes_and_charges and doc.total_taxes_and_charges > 0 -%}"
	)
	receipt_tax_total_condition = (
		"{%- if doc.total_taxes_and_charges or (doc.taxes|selectattr('tax_amount')|sum(attribute='tax_amount')) -%}"
	)
	html = html.replace(positive_tax_total_condition, receipt_tax_total_condition)

	def format_amount(value):
		return f"({value})|abs if _pos_next_credit_note else ({value})"

	item_loop = "{%- for item in doc.items -%}"
	item_tax_total_marker = "<!-- POS Next item tax total -->"
	if receipt_item_taxes and item_tax_total_marker not in html:
		html = html.replace(
			item_loop,
			f"{item_tax_total_marker}\n{{%- set _pos_next_item_tax_total = namespace(amount=0) -%}}\n{item_loop}",
			1,
		)
	item_rate_assignment = (
		"{%- set _pos_next_item_rate = item.price_list_rate "
		"if (item.discount_amount or item.discount_percentage) and item.price_list_rate is not none "
		"else (item.rate if item.rate is not none else (item.price_list_rate or 0)) -%}"
	)
	if item_loop in html and item_rate_assignment not in html:
		html = html.replace(item_loop, item_loop + "\n" + item_rate_assignment, 1)
		html = html.replace("item.qty * (item.price_list_rate or item.rate)", "item.qty * _pos_next_item_rate")
	html = html.replace("item.price_list_rate or item.rate", "_pos_next_item_rate")
	if receipt_item_taxes and "<!-- POS Next item tax -->" not in html:
		row_start = html.find('<div class="row item-details">')
		row_end = html.find("</div>", row_start)
		if row_start < 0 or row_end < 0:
			raise ValueError("POS Next Receipt is missing its expected item details row")
		row = html[row_start:row_end]
		free_branch_start = row.find("{%- if item.is_free_item -%}")
		normal_branch_start = row.find("{%- else -%}", free_branch_start + 1)
		if free_branch_start < 0 or normal_branch_start < 0:
			raise ValueError("POS Next Receipt item details branches have an unexpected structure")
		span_ends = []
		for branch_start in (free_branch_start, normal_branch_start):
			span_end = row.find("</span>", branch_start)
			if span_end < 0:
				raise ValueError("POS Next Receipt item details row has an unexpected structure")
			span_ends.append(span_end + len("</span>"))
		for span_end in sorted(span_ends, reverse=True):
			row = row[:span_end] + "\n" + receipt_item_taxes.strip() + row[span_end:]
		html = html[:row_start] + row.replace(
			'<div class="row item-details">',
			'<div class="row item-details" style="display: table; table-layout: fixed; width: 100%;">',
			1,
		) + html[row_end:]

	total_tax_expression = (
		"doc.total_taxes_and_charges or "
		"(doc.taxes|selectattr('tax_amount')|sum(attribute='tax_amount'))"
	)
	subtotal_expression = f"doc.grand_total - ({total_tax_expression})"
	html = html.replace(
		"doc.grand_total - doc.total_taxes_and_charges",
		f"({subtotal_expression})|abs if _pos_next_credit_note else ({subtotal_expression})",
	)
	for expression in (
		"item.qty",
		"_pos_next_item_rate",
		"item.qty * _pos_next_item_rate",
		"doc.grand_total",
		"payment.amount",
		"doc.paid_amount or 0",
		"doc.change_amount",
		"doc.outstanding_amount",
	):
		original = f'"{{:,.2f}}".format({expression})'
		if expression == "item.qty":
			original = f'"%.0f"|format({expression})'
			replacement = f'"%.0f"|format({format_amount(expression)})'
		else:
			replacement = f'"{{:,.2f}}".format({format_amount(expression)})'
		html = html.replace(original, replacement)
	item_discount_original = '-{{ currency_symbol }} {{ "{:,.2f}".format(item.discount_amount or 0) }}'
	item_discount_total = "((item.discount_amount or 0)|abs) * ((item.qty or 0)|abs)"
	item_discount_replacement = (
		'{{ "" if _pos_next_credit_note else "-" }}{{ currency_symbol }} '
		f'{{{{ "{{:,.2f}}".format({item_discount_total}) }}}}'
	)
	html = html.replace(item_discount_original, item_discount_replacement)
	html = html.replace(
		'-{{ currency_symbol }} {{ "{:,.2f}".format(doc.discount_amount|abs) }}',
		'{{ "" if _pos_next_credit_note else "-" }}{{ currency_symbol }} {{ "{:,.2f}".format(doc.discount_amount|abs) }}',
	)
	html = html.replace(
		"{%- if doc.change_amount > 0 -%}",
		"{%- if doc.change_amount and (_pos_next_credit_note and doc.change_amount|abs > 0 "
		"or not _pos_next_credit_note and doc.change_amount > 0) -%}",
	)
	html = html.replace(
		"{%- if doc.outstanding_amount and doc.outstanding_amount > 0 -%}",
		"{%- if doc.outstanding_amount and (_pos_next_credit_note and doc.outstanding_amount|abs > 0 "
		"or not _pos_next_credit_note and doc.outstanding_amount > 0) -%}",
	)

	if receipt_issuer and "<!-- POS Next DGII issuer RNC -->" not in html:
		company_line = (
			'<div class="text-center bold" style="font-size: 16px; margin-bottom: 8px;">'
			"{{ doc.company }}</div>"
		)
		company_line_end = html.find(company_line)
		if company_line_end < 0:
			raise ValueError("POS Next Receipt is missing its expected company header")
		company_line_end += len(company_line)
		html = html[:company_line_end] + "\n" + receipt_issuer.strip() + html[company_line_end:]

	if "<!-- POS Next DGII receipt details -->" not in html:
		start = html.find("{%- if doc.customer_name -%}")
		if start < 0:
			raise ValueError("POS Next Receipt is missing its customer section")
		end_marker = "{%- endif -%}"
		end = html.find(end_marker, start)
		if end < 0 or "<b>Cliente:</b>" not in html[start:end]:
			raise ValueError("POS Next Receipt customer section has an unexpected structure")
		end += len(end_marker)
		html = html[:start] + receipt_details.strip() + html[end:]

	if receipt_qr and "<!-- POS Next DGII receipt QR -->" not in html:
		thank_you_marker = (
			'<div style="margin-bottom: 4px; font-size: 11px;">¡Gracias por su preferencia!</div>'
		)
		thank_you_end = html.find(thank_you_marker)
		footer_end = -1
		if thank_you_end >= 0:
			footer_end = html.find("</div>", thank_you_end + len(thank_you_marker))
		if footer_end < 0:
			raise ValueError("POS Next Receipt is missing its expected thank-you footer")
		footer_end += len("</div>")
		html = html[:footer_end] + "\n" + receipt_qr.strip() + html[footer_end:]

	if receipt_taxes and "<!-- POS Next tax breakdown -->" not in html:
		subtotal_label = "<span>Subtotal:</span>"
		label = "<span>Impuesto:</span>"
		subtotal_label_start = html.find(subtotal_label)
		label_start = html.find(label)
		if subtotal_label_start < 0 or label_start < 0:
			raise ValueError("POS Next Receipt is missing its subtotal or generic tax row")
		subtotal_row_start = html.rfind('<div class="row" style="font-size: 11px;">', 0, subtotal_label_start)
		row_start = html.rfind('<div class="row" style="font-size: 11px;">', 0, label_start)
		row_end = html.find("</div>", label_start)
		if (
			subtotal_row_start < 0
			or row_start < 0
			or row_end < 0
			or "doc.grand_total" not in html[subtotal_row_start:label_start]
			or "doc.total_taxes_and_charges" not in html[label_start:row_end]
		):
			raise ValueError("POS Next Receipt tax row has an unexpected structure")
		row_end += len("</div>")
		html = html[:subtotal_row_start] + receipt_taxes.strip() + html[row_end:]

	if receipt_item_code and "<!-- POS Next item code -->" not in html:
		item_name_start = html.find('<div class="item-name">{{ item.item_name }}')
		item_name_end = html.find("</div>", item_name_start)
		if item_name_start < 0 or item_name_end < 0:
			raise ValueError("POS Next Receipt is missing its expected item name")
		item_name_end += len("</div>")
		html = html[:item_name_end] + "\n" + receipt_item_code.strip() + html[item_name_end:]

	return html


def _inject_receipt_print_title(html):
	"""Set the print-view title so browser PDF dialogs suggest the invoice number."""
	marker = "<!-- POS Next print title -->"
	if marker in html:
		return html

	print_title = '''<!-- POS Next print title -->
<span id="pos-next-print-filename" data-filename="{{ (doc.dgii_encf or doc.dgii_generated_encf or doc.encf or doc.name or 'invoice')|e }}" hidden></span>
<script>
(function () {
	var filenameElement = document.getElementById("pos-next-print-filename");
	var filename = filenameElement && filenameElement.getAttribute("data-filename");
	if (filename) document.title = filename;
})();
</script>
'''
	return print_title + html


def setup_default_print_format(quiet=False):
	"""
	Set POS Next Receipt as default print format for POS Profiles if not already set.

	Args:
		quiet (bool): If True, suppress detailed logs
	"""
	try:
		# Check if the print format exists
		if not frappe.db.exists("Print Format", "POS Next Receipt"):
			if not quiet:
				log_message(
					"POS Next Receipt print format not found, skipping default setup", level="warning"
				)
			return

		# Get all POS Profiles without a print format
		pos_profiles = frappe.get_all(
			"POS Profile", filters={"print_format": ["in", ["", None]]}, fields=["name"]
		)

		if pos_profiles:
			updated_count = 0
			for profile in pos_profiles:
				try:
					frappe.db.set_value(
						"POS Profile", profile.name, "print_format", "POS Next Receipt", update_modified=False
					)
					if not quiet:
						log_message(f"Set default print format for: {profile.name}", level="info", indent=1)
					updated_count += 1
				except Exception as e:
					log_message(f"Error updating POS Profile {profile.name}: {e!s}", level="error", indent=1)

			if updated_count > 0 and not quiet:
				log_message(
					f"Updated {updated_count} POS Profile(s) with default print format", level="success"
				)

	except Exception as e:
		log_message(f"Error setting up default print format: {e!s}", level="error")
		frappe.log_error(title="Default Print Format Setup Error", message=frappe.get_traceback())


def log_message(message, level="info", indent=0):
	"""
	Standardized logging function with consistent formatting.

	Args:
		message (str): The message to log
		level (str): Log level - info, success, warning, error
		indent (int): Indentation level (0, 1, 2, etc.)
	"""
	indent_str = "  " * indent

	prefixes = {
		"info": "[INFO]",
		"success": "[SUCCESS]",
		"warning": "[WARNING]",
		"error": "[ERROR]",
	}

	prefix = prefixes.get(level, "[INFO]")
	formatted_message = f"{indent_str}{prefix} {message}"

	# Print to console
	print(formatted_message)

	# Also log to frappe logger
	if level == "error":
		logger.error(message)
	elif level == "warning":
		logger.warning(message)
	else:
		logger.info(message)


def reclaim_pos_settings_doctype(quiet=False):
	"""Reclaim the `POS Settings` DocType from ERPNext.

	ERPNext ships a Single `POS Settings` (module Accounts) with
	`invoice_fields`, `pos_search_fields`, `invoice_type` and
	`post_change_gl_entries`. POS Next ships its own non-Single `POS Settings`
	(module POS Next) with per-profile config and a `barcode_rules` child table.
	The POS Next schema mirrors the native fields used by ERPNext's POS client.
	Because ERPNext is in our `required_apps`, its doctype sync runs after ours
	during `bench migrate`, so its JSON wins on disk unless we re-install our
	version after both apps have finished syncing.

	Runs from `after_migrate`. Idempotent: if the live doctype already
	belongs to POS Next (module == 'POS Next' and not Single), it synchronizes
	the current schema without deleting the profile settings table.
	"""
	if not frappe.db.exists("DocType", "POS Settings"):
		if not quiet:
			log_message("POS Settings DocType missing, skipping reclaim", level="warning")
		return

	row = frappe.db.get_value("DocType", "POS Settings", ["module", "issingle"], as_dict=True)
	already_owned = row and row.module == "POS Next" and not row.issingle
	if already_owned:
		if not quiet:
			log_message("POS Settings already owned by POS Next; syncing its schema", level="info")
	elif not row or not is_legacy_erpnext_pos_settings(row.module, row.issingle):
		frappe.throw(
			"Refusing to replace POS Settings because its metadata does not match the expected ERPNext Single DocType. "
			"Review the DocType ownership before migrating."
		)

	if not already_owned and not quiet:
		log_message(
			f"Reclaiming POS Settings DocType (was module={row.module if row else '?'}, "
			f"issingle={row.issingle if row else '?'})",
			level="warning",
		)

	try:
		if not already_owned:
			# ERPNext's Single DocType stores values in tabSingles; retain the
			# separate POS Next table, which holds per-profile settings.
			frappe.db.commit()
			# Preserve ERPNext's native singleton values so they are restored when
			# its POS Settings DocType is synced again after POS Next is uninstalled.
			frappe.db.sql("DELETE FROM `tabDocField` WHERE parent = 'POS Settings'")
			frappe.db.sql("DELETE FROM `tabDocPerm` WHERE parent = 'POS Settings'")
			frappe.db.sql("DELETE FROM `tabDocType` WHERE name = 'POS Settings'")
			frappe.db.commit()
			log_message(
				"Removed ERPNext POS Settings metadata; retained POS Next profile data",
				level="info",
				indent=1,
			)
	except Exception:
		frappe.log_error(
			title="POS Settings Reclaim Error",
			message="Failed to reclaim POS Settings metadata\n\n" + frappe.get_traceback(),
		)
		raise

	try:
		frappe.reload_doc("pos_next", "doctype", "pos_settings", force=True)
		frappe.reload_doc("pos_next", "doctype", "pos_barcode_rules", force=True)
		frappe.reload_doc("pos_next", "doctype", "pos_allowed_locale", force=True)
		frappe.db.commit()
	except Exception:
		frappe.log_error(
			title="POS Settings Reclaim Error",
			message="Failed to reload pos_next doctypes\n\n" + frappe.get_traceback(),
		)
		raise

	after = frappe.db.get_value("DocType", "POS Settings", ["module", "issingle"], as_dict=True)
	if not after or after.module != "POS Next" or after.issingle:
		frappe.log_error(
			title="POS Settings Reclaim Error",
			message=(
				f"Reclaim ran but doctype still wrong: {after}. "
				"ERPNext may be re-importing POS Settings later in the migration."
			),
		)
		log_message(f"Reclaim verification FAILED — doctype is now {after}", level="error")
		return

	if not quiet:
		log_message(
			f"POS Settings reclaimed (module={after.module}, issingle={after.issingle})",
			level="success",
		)
