import frappe


def has_app_permission(user=None):
	"""Show POS Next only to users assigned to at least one POS Profile."""
	user = user or frappe.session.user
	if user == "Administrator":
		return True

	return bool(frappe.db.exists("POS Profile User", {"user": user}))