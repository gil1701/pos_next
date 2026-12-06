import { describe, expect, it } from "vitest";
import { mapExpenseOptions } from "../expenseOptions";

describe("mapExpenseOptions", () => {
	it("shows the configured expense type while retaining its ledger account", () => {
		expect(
			mapExpenseOptions([
				{
					name: "Travel Expenses - TC",
					account_name: "Travel Expenses",
					expense_category_id: "profile-row-1",
					expense_name: "Taxi",
				},
			])
		).toEqual([
			{
				label: "Taxi",
				subtitle: "Travel Expenses · Travel Expenses - TC",
				value: "profile-row-1",
				expense_account: "Travel Expenses - TC",
				expense_category_id: "profile-row-1",
				expense_category: "Taxi",
			},
		]);
	});

	it("keeps the existing account selector behavior for legacy profiles", () => {
		expect(
			mapExpenseOptions([
				{
					name: "Travel Expenses - TC",
					account_name: "Travel Expenses",
				},
			])
		).toEqual([
			{
				label: "Travel Expenses",
				subtitle: "Travel Expenses - TC",
				value: "Travel Expenses - TC",
				expense_account: "Travel Expenses - TC",
				expense_category_id: "",
				expense_category: "Travel Expenses",
			},
		]);
	});
});