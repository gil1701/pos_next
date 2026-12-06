import { describe, expect, it } from "vitest";
import { getRefundUnitAmount } from "../returnTax";

describe("return tax refund amount", () => {
	it("includes the original ITBIS when the return is within 30 days", () => {
		expect(
			getRefundUnitAmount({ rate: 1350, rate_with_tax: 1593, itbis_per_unit: 243 }, true)
		).toBe(1593);
	});

	it("excludes only ITBIS after 30 days", () => {
		expect(
			getRefundUnitAmount({ rate: 1350, rate_with_tax: 1593, itbis_per_unit: 243 }, false)
		).toBe(1350);
	});

	it("does not reduce an exempt item or an item without ITBIS", () => {
		expect(getRefundUnitAmount({ rate: 800, rate_with_tax: 800, itbis_per_unit: 0 }, false)).toBe(
			800
		);
	});
});