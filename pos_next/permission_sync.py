"""Keep POS Next permission customizations additive to standard DocType roles."""

import hashlib
import json
from pathlib import Path


MANAGED_PERMISSION_PREFIX = "pos_next_std_"
CUSTOM_PERMISSION_FIXTURE = Path(__file__).parent / "fixtures" / "custom_docperm.json"
ROLE_FIXTURE = Path(__file__).parent / "fixtures" / "role.json"


def _permission_key(permission):
	return (permission.get("role"), int(permission.get("permlevel") or 0))


def _standard_permission_name(parent, permission):
	key = f"{parent}\0{permission.get('role')}\0{int(permission.get('permlevel') or 0)}"
	digest = hashlib.sha256(key.encode("utf-8")).hexdigest()[:24]
	return f"{MANAGED_PERMISSION_PREFIX}{digest}"


def build_permission_sync_plan(parent, standard_permissions, custom_permissions, app_permissions):
	"""Return permission rows to upsert and app-generated rows that are obsolete."""
	app_permissions = [row for row in app_permissions if row.get("parent") == parent]
	app_names = {row.get("name") for row in app_permissions if row.get("parent") == parent}
	managed_rows = {
		row.get("name"): row
		for row in custom_permissions
		if (row.get("name") or "").startswith(MANAGED_PERMISSION_PREFIX)
	}
	customized_permissions = [
		row
		for row in custom_permissions
		if row.get("name") not in app_names
		and not (row.get("name") or "").startswith(MANAGED_PERMISSION_PREFIX)
	]
	customized_keys = {_permission_key(row) for row in customized_permissions}
	app_keys = {_permission_key(row) for row in app_permissions}

	upserts = {row["name"]: dict(row) for row in app_permissions}
	desired_managed_names = set()
	for standard_permission in standard_permissions:
		key = _permission_key(standard_permission)
		if key in customized_keys or key in app_keys:
			continue

		name = _standard_permission_name(parent, standard_permission)
		desired_managed_names.add(name)
		row = dict(standard_permission)
		row.update(
			{
				"doctype": "Custom DocPerm",
				"name": name,
				"parent": parent,
				"parentfield": "permissions",
				"parenttype": "DocType",
			}
		)
		upserts[name] = row

	obsolete_names = sorted(set(managed_rows) - desired_managed_names)
	return list(upserts.values()), obsolete_names


def _load_app_permissions():
	with CUSTOM_PERMISSION_FIXTURE.open(encoding="utf-8") as fixture_file:
		return json.load(fixture_file)


def _load_pos_roles():
	with ROLE_FIXTURE.open(encoding="utf-8") as fixture_file:
		return {row["name"] for row in json.load(fixture_file)}


def sync_permission_matrix():
	"""Sync POS Next permissions while preserving every standard DocPerm row.

	Frappe replaces a DocType's full permission list with its Custom DocPerm rows
	when even one custom row exists. Therefore, for affected DocTypes, mirror the
	standard DocPerm rows into managed Custom DocPerm records before adding the
	POS Next fixture rows. Existing site-specific Custom DocPerms are preserved.
	"""
	import frappe

	app_permissions = _load_app_permissions()
	pos_roles = _load_pos_roles()
	parents = {row["parent"] for row in app_permissions}
	parents.update(
		row["parent"]
		for row in frappe.get_all(
			"Custom DocPerm",
			filters={"role": ["in", sorted(pos_roles)]},
			fields=["parent"],
		)
		if row.get("parent")
	)
	custom_perm_fields = {field.fieldname for field in frappe.get_meta("Custom DocPerm").fields}

	for parent in sorted(parents):
		if not frappe.db.exists("DocType", parent):
			continue

		standard_permissions = frappe.get_all(
			"DocPerm", filters={"parent": parent}, fields=["*"]
		)
		custom_permissions = frappe.get_all(
			"Custom DocPerm", filters={"parent": parent}, fields=["*"]
		)
		upserts, obsolete_names = build_permission_sync_plan(
			parent, standard_permissions, custom_permissions, app_permissions
		)
		existing_names = {row.get("name") for row in custom_permissions}

		for permission in upserts:
			values = {key: value for key, value in permission.items() if key in custom_perm_fields}
			values.update(
				{
					"parent": parent,
					"parentfield": "permissions",
					"parenttype": "DocType",
				}
			)
			name = permission["name"]
			if name in existing_names:
				doc = frappe.get_doc("Custom DocPerm", name)
				doc.update(values)
				doc.save(ignore_permissions=True)
			else:
				frappe.get_doc({"doctype": "Custom DocPerm", "name": name, **values}).insert(
					ignore_permissions=True
				)

		for name in obsolete_names:
			frappe.delete_doc("Custom DocPerm", name, force=True, ignore_permissions=True)