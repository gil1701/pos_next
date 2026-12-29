import { describe, expect, it } from "vitest";
import { buildReceiptTaxBreakdown, getReceiptItemTaxAmounts } from "../receiptTaxes";

const labels = {
	"Subtotal:": "Subtotal:",
	"Tax": "Impuesto",
	"Tax types:": "Tipos de impuesto:",
	"Total taxes:": "Total impuestos:",
};
const translate = (label) => labels[label] || label;
const formatCurrency = (amount) => `$${Number(amount).toFixed(2)}`;

describe("receipt tax breakdown", () => {
	it("prints each ERPNext tax description and amount plus the combined total", () => {
		const html = buildReceiptTaxBreakdown(
			{
				grand_total: 136.5,
				total_taxes_and_charges: 36.5,
				taxes: [
					{ description: "ITBIS", account_head: "ITBIS - C", rate: 18, tax_amount: 18 },
					{ description: "Selectivo al consumo", rate: 18.5, tax_amount: 18.5 },
				],
			},
			translate,
			formatCurrency
		);

		expect(html).toContain("ITBIS @ (18%):</span><span>$18.00");
		expect(html).toContain("Selectivo al consumo @ (18.5%):</span><span>$18.50");
		expect(html).toContain("Total impuestos:</span><span>$36.50");
		expect(html).toContain("Subtotal:</span><span>$0.00</span><span>$100.00");
		expect(html.match(/Subtotal:/g)).toHaveLength(1);
		expect(html).not.toContain("Impuesto:</span>");
	});

	it("does not show tax types without line amounts when only a combined total exists", () => {
		const html = buildReceiptTaxBreakdown(
			{
				grand_total: 118,
				total_tax: 18,
				taxes: [{ description: "ITBIS", rate: 18 }],
			},
			translate,
			formatCurrency
		);

		expect(html).not.toContain("Tipos de impuesto:");
		expect(html).not.toContain("ITBIS @ (18%)");
		expect(html).toContain("Total impuestos:</span><span>$18.00");
		expect(html).not.toContain("ITBIS @ (18%):</span><span>");
		expect(html).toContain("Subtotal:</span><span>$0.00</span><span>$100.00");
		expect(html.match(/Subtotal:/g)).toHaveLength(1);
	});

	it("prints item tax amounts and groups tax rows by type and rate", () => {
		const invoice = {
			grand_total: 1230,
			total_taxes_and_charges: 230,
			items: [
				{ name: "row-1", item_code: "SKU-1", qty: 1, rate: 1000, amount: 1000 },
				{ name: "row-2", item_code: "SKU-2", qty: 1, rate: 0, amount: 0 },
			],
			taxes: [
				{
					description: "ITBIS",
					account_head: "ITBIS - C",
					rate: 16,
					tax_amount: 100,
					item_wise_tax_detail: JSON.stringify({ "SKU-1": [16, 100] }),
				},
				{
					description: "ITBIS",
					account_head: "ITBIS - C",
					rate: 16,
					tax_amount: 50,
					item_wise_tax_detail: JSON.stringify({ "SKU-1": [16, 50] }),
				},
				{
					description: "ITBIS",
					account_head: "ITBIS - C",
					rate: 18,
					tax_amount: 80,
					item_wise_tax_detail: JSON.stringify({ "SKU-2": [18, 80] }),
				},
			],
		};

		expect(getReceiptItemTaxAmounts(invoice)).toEqual([150, 80]);
		const html = buildReceiptTaxBreakdown(invoice, translate, formatCurrency);

		expect(html).toContain("ITBIS @ (16%):</span><span>$150.00");
		expect(html).toContain("ITBIS @ (18%):</span><span>$80.00");
		expect(html.match(/ITBIS @ \(16%\):/g)).toHaveLength(1);
		expect(html).toContain("Subtotal:</span><span>$230.00</span><span>$1000.00");
		expect(html).toContain('class="total-row total-tax-row"');
	});

	it("splits a combined tax row using item rates and replaces its stale label rate", () => {
		const html = buildReceiptTaxBreakdown(
			{
				grand_total: 8350,
				total_taxes_and_charges: 850,
				items: [
					{
						name: "item-0",
						item_code: "PROD-0",
						amount: 2500,
						item_tax_rate: JSON.stringify({ "ITBIS - OPSO": 0 }),
					},
					{
						name: "item-18",
						item_code: "PROD-18",
						amount: 2500,
						item_tax_rate: JSON.stringify({ "ITBIS - OPSO": 18 }),
					},
					{
						name: "item-16",
						item_code: "PROD-16",
						amount: 2500,
						item_tax_rate: JSON.stringify({ "ITBIS - OPSO": 16 }),
					},
				],
				taxes: [
					{
						description: "ITBIS 18%",
						account_head: "ITBIS - OPSO",
						rate: 18,
						charge_type: "On Net Total",
						tax_amount: 850,
					},
				],
			},
			translate,
			formatCurrency
		);

		expect(html).toContain("ITBIS @ (18%):</span><span>$450.00");
		expect(html).toContain("ITBIS @ (16%):</span><span>$400.00");
		expect(html).not.toContain("ITBIS 18%:");
		expect(html).toContain("Total impuestos:</span><span>$850.00");
	});

	it("prints credit-note ITBIS and other taxes as positive amounts when the aggregate is zero", () => {
		const html = buildReceiptTaxBreakdown(
			{
				is_return: 1,
				dgii_ecf_type: "34",
				grand_total: -1593,
				total_taxes_and_charges: 0,
				taxes: [
					{ description: "ITBIS", rate: 18, tax_amount: -243 },
					{ description: "Selectivo al consumo", rate: 10, tax_amount: -50 },
				],
			},
			translate,
			formatCurrency
		);

		expect(html).toContain("ITBIS @ (18%):</span><span>$243.00");
		expect(html).toContain("Selectivo al consumo @ (10%):</span><span>$50.00");
		expect(html).toContain("Total impuestos:</span><span>$293.00");
		expect(html).toContain("Subtotal:</span><span>$0.00</span><span>$1300.00");
	});

	it("escapes configured tax labels and omits the section when no taxes were charged", () => {
		const html = buildReceiptTaxBreakdown(
			{
				grand_total: 110,
				total_taxes_and_charges: 10,
				taxes: [{ description: "ITBIS <18%>", tax_amount: 10 }],
			},
			translate,
			formatCurrency
		);

		expect(html).toContain("ITBIS &lt;18%&gt;");
		expect(buildReceiptTaxBreakdown({ grand_total: 100 }, translate, formatCurrency)).toBe("");
	});
});