"""Pure guards for installation-time compatibility migrations."""


def is_legacy_erpnext_pos_settings(module, is_single):
	"""Return whether POS Settings matches ERPNext's legacy Single DocType."""
	return module == "Accounts" and str(is_single) in {"1", "True", "true"}