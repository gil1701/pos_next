import frappe

FLOW_AGENT_NAME = "pos_next/POS Product Assistant"


def _roles_allow_access(role_rows, user_roles):
	allowed_roles = {row.role for row in role_rows}
	return not allowed_roles or not allowed_roles.isdisjoint(user_roles)


@frappe.whitelist()
def get_flow_assistant_status():
	"""Return whether the current user can use the configured POS Flow assistant."""
	if frappe.session.user == "Guest":
		return {"available": False}

	if not all(
		frappe.db.exists("DocType", doctype)
		for doctype in ("Flow Session", "Flow Agent", "Flow Model")
	):
		return {"available": False}
	if not frappe.db.exists("Flow Agent", FLOW_AGENT_NAME):
		return {"available": False}

	try:
		from frappe.flow.lib.model import is_enabled
	except ImportError:
		return {"available": False}

	if (
		not is_enabled()
		or not frappe.has_permission("Flow Session", "read")
		or not frappe.has_permission("Flow Session", "create")
		or not frappe.has_permission("Flow Agent", "read", FLOW_AGENT_NAME)
	):
		return {"available": False}

	agent = frappe.get_cached_doc("Flow Agent", FLOW_AGENT_NAME)
	if not agent.enabled:
		return {"available": False}

	if not frappe.has_permission("Flow Model", "read", agent.model):
		return {"available": False}

	user_roles = set(frappe.get_roles())
	if not _roles_allow_access(agent.roles, user_roles):
		return {"available": False}

	model = frappe.get_cached_doc("Flow Model", agent.model)
	if not model.enabled or model.embedding or not _roles_allow_access(model.roles, user_roles):
		return {"available": False}

	return {"available": True}