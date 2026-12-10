export function filterAvailableItems(items) {
	if (!Array.isArray(items)) return [];

	return items.filter((item) => {
		if (Number(item?.has_variants) === 1) return true;

		const tracksStock = Number(item?.is_stock_item) === 1 || Number(item?.is_bundle) === 1;
		if (!tracksStock) return true;

		const availableQty = Number(item.actual_qty ?? item.stock_qty ?? 0);
		return Number.isFinite(availableQty) && availableQty > 0;
	});
}