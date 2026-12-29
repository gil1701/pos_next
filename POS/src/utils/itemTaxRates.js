export function resolveItemTaxRate(itemTaxRates, accountHead, fallbackRate) {
	const hasItemRate =
		itemTaxRates && Object.prototype.hasOwnProperty.call(itemTaxRates, accountHead);
	if (!hasItemRate) return Number.parseFloat(fallbackRate) || 0;

	const configuredRate = itemTaxRates[accountHead];
	const normalizedRate = typeof configuredRate === "string" ? configuredRate.trim().toLowerCase() : "";
	const isNotApplicable = ["not applicable", "n/a", "na"].includes(normalizedRate);
	const parsedRate = Number.parseFloat(configuredRate);

	return isNotApplicable ? 0 : Number.isFinite(parsedRate) ? parsedRate : 0;
}