export function normalizeDgiiTaxId(value) {
	return String(value || "").replace(/[^0-9]/g, "");
}

export function requiresDgiiTaxpayer(ecfType, grandTotal, buyerIdentityPolicy) {
	const type = String(ecfType);
	if (!buyerIdentityPolicy || !Array.isArray(buyerIdentityPolicy.required_types)) return true;
	if (buyerIdentityPolicy.required_types.map(String).includes(type)) return true;
	const threshold = Number(buyerIdentityPolicy.threshold_amount);
	return (
		type === String(buyerIdentityPolicy.threshold_type || "") &&
		Number.isFinite(threshold) &&
		Number(grandTotal || 0) >= threshold
	);
}

export function isDgiiTaxpayerVerified(taxId, taxpayer) {
	const normalizedTaxId = normalizeDgiiTaxId(taxId);
	return (
		Boolean(taxpayer?.found && taxpayer?.active) &&
		[9, 11].includes(normalizedTaxId.length) &&
		normalizeDgiiTaxId(taxpayer.tax_id) === normalizedTaxId
	);
}

export async function lookupVerifiedDgiiTaxpayer(taxId, lookup) {
	const normalizedTaxId = normalizeDgiiTaxId(taxId);
	if (![9, 11].includes(normalizedTaxId.length)) {
		return { normalizedTaxId, taxpayer: null, verified: false };
	}

	const response = await lookup(normalizedTaxId);
	const taxpayer = response?.message ?? response;
	return {
		normalizedTaxId,
		taxpayer,
		verified: isDgiiTaxpayerVerified(normalizedTaxId, taxpayer),
	};
}

export function buildPosEcfPayload({
	enabled,
	ecfType,
	grandTotal,
	taxId,
	taxpayer,
	buyerIdentityPolicy,
}) {
	if (!enabled) return {};

	const payload = { dgii_ecf_type: String(ecfType || "32") };
	if (
		requiresDgiiTaxpayer(payload.dgii_ecf_type, grandTotal, buyerIdentityPolicy) &&
		isDgiiTaxpayerVerified(taxId, taxpayer)
	) {
		payload.dgii_customer_tax_id = normalizeDgiiTaxId(taxId);
	}
	return payload;
}