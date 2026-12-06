export function getRefundUnitAmount(item, itbisRefundAllowed = true) {
	const amount = Number(item?.rate_with_tax ?? item?.rate ?? 0);
	const itbis = Number(item?.itbis_per_unit ?? 0);
	if (!Number.isFinite(amount)) return 0;
	if (itbisRefundAllowed || !Number.isFinite(itbis)) return amount;
	return Math.max(0, amount - itbis);
}