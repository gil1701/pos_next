export const DGII_RFCE_TAXPAYER_THRESHOLD = 250000;
export const DGII_ECF_TYPES_REQUIRING_TAXPAYER = ["31", "44", "45"];

export function normalizeDgiiTaxId(value) {
	return String(value || "").replace(/[^0-9]/g, "");
}

export function requiresDgiiTaxpayer(ecfType, grandTotal) {
	const type = String(ecfType);
	return (
		DGII_ECF_TYPES_REQUIRING_TAXPAYER.includes(type) ||
		(type === "32" && Number(grandTotal || 0) >= DGII_RFCE_TAXPAYER_THRESHOLD)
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

export function buildPosEcfPayload({ enabled, ecfType, grandTotal, taxId, taxpayer }) {
	if (!enabled) return {};

	const payload = { dgii_ecf_type: String(ecfType || "32") };
	if (
		requiresDgiiTaxpayer(payload.dgii_ecf_type, grandTotal) &&
		isDgiiTaxpayerVerified(taxId, taxpayer)
	) {
		payload.dgii_customer_tax_id = normalizeDgiiTaxId(taxId);
	}
	return payload;
}