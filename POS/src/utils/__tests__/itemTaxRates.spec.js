import { describe, expect, it } from "vitest";
import { resolveItemTaxRate } from "../itemTaxRates";

describe("POS item tax rates", () => {
	it("does not fall back to the profile rate for an ERPNext N/A item rate", () => {
		const items = [
			{ amount: 2500, item_tax_rate: { "ITBIS - OPSO": 18 } },
			{ amount: 2500, item_tax_rate: { "ITBIS - OPSO": 16 } },
			{ amount: 2500, item_tax_rate: { "ITBIS - OPSO": "N/A" } },
		];
		const taxTotal = items.reduce(
			(total, item) =>
				total + (item.amount * resolveItemTaxRate(item.item_tax_rate, "ITBIS - OPSO", 18)) / 100,
			0
		);

		expect(taxTotal).toBe(850);
	});

	it("uses the profile rate only when the item has no rate for that account", () => {
		expect(resolveItemTaxRate({}, "ITBIS - OPSO", 18)).toBe(18);
	});

	it("treats ERPNext's not-applicable label as an exempt rate", () => {
		expect(resolveItemTaxRate({ "ITBIS - OPSO": "Not Applicable" }, "ITBIS - OPSO", 18)).toBe(0);
	});
});