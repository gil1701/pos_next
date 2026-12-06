import { describe, expect, it } from "vitest"
import {
	areClosingAmountsEntered,
	initializeClosingPayments,
} from "@/utils/shiftClosing"

describe("POS shift closing counted amounts", () => {
	it("starts blank and unconfirmed instead of treating zero as counted", () => {
		const payments = initializeClosingPayments([
			{ mode_of_payment: "Cash", expected_amount: 100, closing_amount: 0 },
		])

		expect(payments[0].closing_amount).toBe("")
		expect(payments[0]._touched).toBe(false)
		expect(areClosingAmountsEntered(payments)).toBe(false)
	})

	it("accepts an explicitly entered zero and rejects blank amounts", () => {
		expect(
			areClosingAmountsEntered([
				{ mode_of_payment: "Cash", closing_amount: 0, _touched: true },
			]),
		).toBe(true)
		expect(
			areClosingAmountsEntered([
				{ mode_of_payment: "Cash", closing_amount: "", _touched: true },
			]),
		).toBe(false)
	})
})
