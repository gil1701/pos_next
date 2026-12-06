def apply_ecf44_tax_exemption(invoice, ecf_type=None):
	"""Clear POS-profile taxes for e-CF 44, whose item indicators are all exempt."""
	ec_type = str(ecf_type or invoice.get("dgii_ecf_type") or "").strip()
	if ec_type != "44" or not invoice.get("is_pos") or invoice.get("is_return"):
		return False

	invoice.set("taxes", [])
	invoice.set("taxes_and_charges", None)
	return True


def apply_ecf44_tax_exemption_after_validation(invoice, ecf_type=None):
	"""Reapply e-CF 44 exemption after ERPNext repopulates POS-profile taxes."""
	has_tax_data = bool(
		invoice.get("taxes_and_charges")
		or invoice.get("taxes")
		or invoice.get("total_taxes_and_charges")
		or invoice.get("base_total_taxes_and_charges")
	)
	if not apply_ecf44_tax_exemption(invoice, ecf_type):
		return False

	if has_tax_data:
		invoice.calculate_taxes_and_totals()
	return True