function toNumber(value, fallback = 0) {
	const number = Number(value);
	return Number.isFinite(number) ? number : fallback;
}

function isEnabled(value) {
	return value === true || value === 1 || value === "1";
}

export function mapQuotationInvoiceItems(items = [], recalculateItem = () => {}) {
	if (!Array.isArray(items)) return [];

	return items.map((item) => {
		const quantity = toNumber(item.qty ?? item.quantity, 1);
		const isFreeItem = isEnabled(item.is_free_item);
		const rate = isFreeItem ? 0 : toNumber(item.rate ?? item.price_list_rate);
		const priceListRate = isFreeItem
			? 0
			: toNumber(item.price_list_rate ?? item.rate);
		const discountPercentage = toNumber(item.discount_percentage);
		const unitDiscount = toNumber(item.discount_amount);
		const hasDiscount = discountPercentage > 0 || unitDiscount > 0;
		const isManuallyEdited =
			!isFreeItem &&
			(isEnabled(item.is_rate_manually_edited) ||
				(!hasDiscount && Math.abs(rate - priceListRate) > 0.000001));

		const mappedItem = {
			...item,
			quantity,
			rate,
			price_list_rate: priceListRate,
			discount_percentage: isFreeItem ? 0 : discountPercentage,
			discount_amount: isFreeItem
				? 0
				: discountPercentage > 0
					? (priceListRate * quantity * discountPercentage) / 100
					: unitDiscount * quantity,
			uom: item.uom || item.stock_uom,
			conversion_factor: toNumber(item.conversion_factor ?? 1, 1),
			is_free_item: isFreeItem ? 1 : 0,
			is_rate_manually_edited: isManuallyEdited ? 1 : 0,
			original_rate: isManuallyEdited
				? toNumber(item.original_rate ?? item.price_list_rate ?? item.rate)
				: item.original_rate || null,
		};

		if (!isFreeItem && discountPercentage === 0 && unitDiscount > 0) {
			mappedItem.discount_mode = "amount";
		}

		recalculateItem(mappedItem);
		return mappedItem;
	});
}