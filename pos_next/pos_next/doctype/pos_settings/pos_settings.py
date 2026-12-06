# Copyright (c) 2025, Youssef Restom and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt


def _dgii_encf_installed():
	return "dgii_encf" in frappe.get_installed_apps()


def _is_global_ecf_enabled(company):
	from pos_next.api.dgii import _is_global_ecf_enabled as is_enabled

	return bool(is_enabled(company))


def _validate_ecf_dependency(enabled, pos_profile=None, previous_enabled=0):
	if not cint(enabled) or cint(previous_enabled):
		return

	if not _dgii_encf_installed():
		frappe.throw(
			_("Install and migrate dgii_encf before enabling electronic invoicing."),
			title=_("dgii_encf Required"),
		)

	company = frappe.db.get_value("POS Profile", pos_profile, "company") if pos_profile else None
	if not company or not _is_global_ecf_enabled(company):
		frappe.throw(
			_("Enable electronic invoicing in ECF Settings for this company's POS Profile before enabling it in POS Next."),
			title=_("Electronic Invoicing Disabled"),
		)


class POSSettings(Document):
	def validate(self):
		"""Validate POS Settings"""
		previous = self.get_doc_before_save()
		_validate_ecf_dependency(
			self.enable_electronic_invoicing,
			self.pos_profile,
			previous.get("enable_electronic_invoicing") if previous else 0,
		)

		# Guard against None values and validate discount percentage
		max_discount = flt(self.max_discount_allowed)
		if max_discount < 0 or max_discount > 100:
			frappe.throw("Max Discount Allowed must be between 0 and 100")

		# Guard against None values and validate search limit
		if self.use_limit_search:
			search_limit = cint(self.search_limit)
			if search_limit <= 0:
				frappe.throw("Search Limit must be greater than 0")

		# Validate use_exact_amount cannot be enabled with credit sale or partial payment
		if cint(self.use_exact_amount):
			if cint(self.allow_credit_sale):
				frappe.throw(
					"'Use Exact Amount for Non-Cash' cannot be enabled together with 'Allow Credit Sale'. "
					"Please disable Credit Sale first."
				)
			if cint(self.allow_partial_payment):
				frappe.throw(
					"'Use Exact Amount for Non-Cash' cannot be enabled together with 'Allow Partial Payment'. "
					"Please disable Partial Payment first."
				)

	def on_update(self):
		"""Sync allow_negative_stock with Stock Settings"""
		self.sync_negative_stock_setting()

	def sync_negative_stock_setting(self):
		"""
		Synchronize allow_negative_stock with Stock Settings.

		When enabled in POS Settings, it enables the global Stock Settings.
		When disabled, it only disables global Stock Settings if no other
		POS Settings have it enabled.

		Note: Runs in the same transaction as the save, no manual commits.
		"""
		current_stock_setting = cint(
			frappe.db.get_single_value("Stock Settings", "allow_negative_stock") or 0
		)

		if cint(self.allow_negative_stock):
			# Enable Stock Settings if not already enabled
			if not current_stock_setting:
				frappe.db.set_single_value("Stock Settings", "allow_negative_stock", 1, update_modified=False)
				frappe.msgprint(
					"Stock Settings 'Allow Negative Stock' has been automatically enabled.",
					indicator="green",
					alert=True,
				)
		else:
			# Only disable if no other enabled POS Settings have it enabled
			if current_stock_setting:
				# Use count for better performance and clarity
				other_enabled_count = frappe.db.count(
					"POS Settings",
					{
						"allow_negative_stock": 1,
						"enabled": 1,  # Only check enabled POS Settings
						"name": ["!=", self.name],
					},
				)

				if other_enabled_count == 0:
					frappe.db.set_single_value(
						"Stock Settings", "allow_negative_stock", 0, update_modified=False
					)
					frappe.msgprint(
						"Stock Settings 'Allow Negative Stock' has been automatically disabled.",
						indicator="orange",
						alert=True,
					)


@frappe.whitelist()
def get_pos_settings(pos_profile):
	"""
	Get POS Settings for a specific POS Profile.

	Also injects the current global Stock Settings value to show the actual
	source of truth, preventing confusion when the checkbox appears enabled
	but the global setting was changed elsewhere.
	"""
	from frappe import _

	if not pos_profile:
		return None

	# Check if user has access to this POS Profile
	has_access = frappe.db.exists("POS Profile User", {"parent": pos_profile, "user": frappe.session.user})

	if not has_access and not frappe.has_permission("POS Settings", "read"):
		frappe.throw(_("You don't have access to this POS Profile"))

	from pos_next.api.constants import merge_pos_settings

	row = frappe.db.get_value("POS Settings", {"pos_profile": pos_profile}, "*", as_dict=True)

	# If no settings exist, create default settings
	if not row:
		row = create_default_settings(pos_profile)

	# Runtime flags (miraaya_installed, magento_loyalty_available) are not columns
	settings = merge_pos_settings(row)

	# Inject the current global Stock Settings value for transparency
	# This helps UI reflect the actual state even if multiple POS Settings exist
	settings["_global_allow_negative_stock"] = cint(
		frappe.db.get_single_value("Stock Settings", "allow_negative_stock") or 0
	)

	from pos_next.integrations.registry import extend_bootstrap_settings

	extend_bootstrap_settings(settings, pos_profile)

	return settings


def create_default_settings(pos_profile):
	"""Create default POS Settings for a POS Profile"""
	doc = frappe.new_doc("POS Settings")
	doc.pos_profile = pos_profile
	doc.enabled = 1
	doc.enable_electronic_invoicing = 0
	doc.insert()

	return doc.as_dict()


def _filter_pos_settings_updates(settings):
	"""Keep only editable DocType fields and strip client-controlled metadata."""
	meta = frappe.get_meta("POS Settings")
	updates = {}

	for field in meta.fields:
		fieldname = field.fieldname
		if not fieldname or fieldname == "pos_profile" or fieldname not in settings:
			continue

		value = settings[fieldname]
		if field.fieldtype in {"Table", "Table MultiSelect"} and isinstance(value, list):
			child_meta = frappe.get_meta(field.options)
			child_fields = {child.fieldname for child in child_meta.fields if child.fieldname}
			child_fields.add("name")
			server_fields = {
				"doctype",
				"owner",
				"creation",
				"modified",
				"modified_by",
				"docstatus",
				"parent",
				"parenttype",
				"parentfield",
				"idx",
			}
			value = [
				{
					key: child_value
					for key, child_value in row.items()
					if key in child_fields and key not in server_fields
				}
				if isinstance(row, dict)
				else row
				for row in value
			]

		updates[fieldname] = value

	return updates


def _save_pos_settings(doc, updates):
	"""Save updates, retrying once after a concurrent edit using the fresh row."""
	if all(doc.get(fieldname) == value for fieldname, value in updates.items()):
		return doc

	doc.update(updates)
	try:
		doc.save()
	except frappe.TimestampMismatchError:
		doc.reload()
		if all(doc.get(fieldname) == value for fieldname, value in updates.items()):
			return doc
		doc.update(updates)
		doc.save()

	return doc


@frappe.whitelist()
def update_pos_settings(pos_profile, settings):
	"""Update POS Settings for a POS Profile"""
	import json

	from frappe import _

	if isinstance(settings, str):
		settings = json.loads(settings)
	if not isinstance(settings, dict):
		frappe.throw(_("Invalid POS Settings payload"))

	# Check if user has access to this POS Profile
	has_access = frappe.db.exists("POS Profile User", {"parent": pos_profile, "user": frappe.session.user})

	if not has_access and not frappe.has_permission("POS Settings", "write"):
		frappe.throw(_("You don't have permission to update this POS Profile"))
	settings = _filter_pos_settings_updates(settings)
	# Check if settings exist
	existing = frappe.db.exists("POS Settings", {"pos_profile": pos_profile})

	if existing:
		doc = frappe.get_doc("POS Settings", existing)
		_save_pos_settings(doc, settings)
	else:
		doc = frappe.new_doc("POS Settings")
		doc.pos_profile = pos_profile
		doc.update(settings)
		doc.insert()

	return doc.as_dict()


@frappe.whitelist()
def check_dgii_encf_installation(pos_profile):
	"""Check whether the required e-CF integration app is installed on this site."""
	if not pos_profile:
		frappe.throw(_("POS Profile not found"))

	has_access = frappe.db.exists(
		"POS Profile User", {"parent": pos_profile, "user": frappe.session.user}
	)
	if not has_access and not frappe.has_permission("POS Settings", "write"):
		frappe.throw(_("You don't have permission to verify the e-CF integration."))

	installed = _dgii_encf_installed()
	company = frappe.db.get_value("POS Profile", pos_profile, "company")
	global_enabled = bool(installed and company and _is_global_ecf_enabled(company))
	if not installed:
		message = _("dgii_encf is not installed. Install and migrate it before enabling e-CF.")
	elif global_enabled:
		message = _("dgii_encf is installed and electronic invoicing is enabled for this company.")
	else:
		message = _("Electronic invoicing is disabled in ECF Settings for this company. Enable it there before enabling e-CF in POS Next.")

	return {
		"installed": installed,
		"global_enabled": global_enabled,
		"enabled": global_enabled,
		"company": company,
		"message": message,
	}
