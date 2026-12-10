import { describe, expect, it } from "vitest";
import { filterAvailableItems } from "../itemAvailability";

describe("filterAvailableItems", () => {
	it("hides stock items and bundles without available quantity", () => {
		const items = [
			{ item_code: "OUT", is_stock_item: 1, actual_qty: 0 },
			{ item_code: "NEGATIVE", is_stock_item: 1, actual_qty: -1 },
			{ item_code: "IN", is_stock_item: 1, actual_qty: 2 },
			{ item_code: "EMPTY-BUNDLE", is_bundle: 1, actual_qty: 0 },
			{ item_code: "BUNDLE", is_bundle: 1, actual_qty: 1 },
			{ item_code: "SERVICE", is_stock_item: 0, actual_qty: 0 },
			{ item_code: "VARIANT-TEMPLATE", is_stock_item: 1, has_variants: 1, actual_qty: 0 },
		];

		expect(filterAvailableItems(items).map((item) => item.item_code)).toEqual([
			"IN",
			"BUNDLE",
			"SERVICE",
			"VARIANT-TEMPLATE",
		]);
	});

	it("uses stock quantity when actual quantity is unavailable", () => {
		expect(
			filterAvailableItems([
				{ item_code: "STOCK-QTY", is_stock_item: 1, stock_qty: 3 },
				{ item_code: "NO-STOCK", is_stock_item: 1, stock_qty: 0 },
			]).map((item) => item.item_code)
		).toEqual(["STOCK-QTY"]);
	});
});