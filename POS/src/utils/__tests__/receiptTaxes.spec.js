import { describe, expect, it } from "vitest";
import { buildReceiptTaxBreakdown } from "../receiptTaxes";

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

		expect(html).toContain("ITBIS (18%):</span><span>$18.00");
		expect(html).toContain("Selectivo al consumo (18.5%):</span><span>$18.50");
		expect(html).toContain("Total impuestos:</span><span>$36.50");
		expect(html.match(/Subtotal:/g)).toHaveLength(1);
		expect(html).not.toContain("Impuesto:</span>");
	});

	it("shows configured tax names but does not invent per-tax amounts when only a combined total exists", () => {
		const html = buildReceiptTaxBreakdown(
			{
				grand_total: 118,
				total_tax: 18,
				taxes: [{ description: "ITBIS", rate: 18 }],
			},
			translate,
			formatCurrency
		);

		expect(html).toContain("Tipos de impuesto:");
		expect(html).toContain("ITBIS (18%)");
		expect(html).toContain("Total impuestos:</span><span>$18.00");
		expect(html).not.toContain("ITBIS (18%):</span><span>");
		expect(html.match(/Subtotal:/g)).toHaveLength(1);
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

		expect(html).toContain("ITBIS (18%):</span><span>$243.00");
		expect(html).toContain("Selectivo al consumo (10%):</span><span>$50.00");
		expect(html).toContain("Total impuestos:</span><span>$293.00");
		expect(html).toContain("Subtotal:</span><span>$1300.00");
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