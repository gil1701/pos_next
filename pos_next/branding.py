def ensure_encrypted_signature(doc):
	"""Generate and persist the branding signature if it is missing."""
	if doc.encrypted_signature:
		return False

	doc.save(ignore_permissions=True)
	if not doc.encrypted_signature:
		raise RuntimeError("BrainWise Branding signature is still missing after save")
	return True