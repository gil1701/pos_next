import { describe, expect, it, vi } from "vitest";
import { mapQuotationInvoiceItems } from "../quotationInvoice";

describe("mapQuotationInvoiceItems", () => {
	it("maps ERPNext quantities and keeps line discounts, UOM, tax, and stock details", () => {
		const recalculateItem = vi.fn();
		const mapped = mapQuotationInvoiceItems(
			[
				{
					item_code: "ITEM-001",
					item_name: "Coffee",
					qty: 2,
					rate: 90,
					price_list_rate: 100,
					discount_percentage: 10,
					discount_amount: 10,
					uom: "Box",
					stock_uom: "Nos",
					conversion_factor: 6,
					warehouse: "Main - CO",
					item_tax_template: "VAT - CO",
					item_tax_rate: '{"VAT - CO": 18}',
				},
			],
			recalculateItem
		);

		expect(mapped).toHaveLength(1);
		expect(mapped[0]).toMatchObject({
			item_code: "ITEM-001",
			item_name: "Coffee",
			quantity: 2,
			rate: 90,
			price_list_rate: 100,
			discount_percentage: 10,
			discount_amount: 20,
			uom: "Box",
			stock_uom: "Nos",
			conversion_factor: 6,
			warehouse: "Main - CO",
			item_tax_template: "VAT - CO",
			item_tax_rate: '{"VAT - CO": 18}',
		});
		expect(recalculateItem).toHaveBeenCalledWith(mapped[0]);
	});

	it("converts a fixed per-unit discount to the cart's line amount", () => {
		const mapped = mapQuotationInvoiceItems([
			{
				item_code: "ITEM-002",
				qty: 3,
				rate: 96,
				price_list_rate: 100,
				discount_amount: 4,
			},
		]);

		expect(mapped[0]).toMatchObject({
			quantity: 3,
			discount_amount: 12,
			discount_mode: "amount",
		});
	});

	it("preserves a manually reduced rate and free invoice rows", () => {
		const mapped = mapQuotationInvoiceItems([
			{
				item_code: "ITEM-003",
				qty: 1,
				rate: 85,
				price_list_rate: 100,
				discount_percentage: 0,
				discount_amount: 0,
			},
			{
				item_code: "ITEM-004",
				qty: 2,
				rate: 0,
				price_list_rate: 0,
				is_free_item: 1,
			},
		]);

		expect(mapped[0]).toMatchObject({
			is_rate_manually_edited: 1,
			original_rate: 100,
		});
		expect(mapped[1]).toMatchObject({
			quantity: 2,
			rate: 0,
			price_list_rate: 0,
			is_free_item: 1,
		});
	});
});