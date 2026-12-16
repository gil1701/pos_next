import { describe, expect, it, vi } from "vitest"

vi.mock("@/utils/apiWrapper", () => ({ call: vi.fn() }))
vi.mock("@/utils/offline/offlineReceiptCache", () => ({
	getOfflineReceiptPayload: vi.fn(),
}))
vi.mock("@/utils/offline/sync", () => ({
	getOfflineInvoiceByOfflineId: vi.fn(),
}))
vi.mock("@/utils/offline/workerClient", () => ({
	offlineWorker: { markOfflineInvoicePrinted: vi.fn() },
}))
vi.mock("@/stores/posSettings", () => ({
	usePOSSettingsStore: () => ({ settings: {} }),
}))
vi.mock("@/utils/qzTray", () => ({ printHTML: vi.fn() }))

import { buildReceiptHTML, printInvoice, printInvoiceByName, silentPrintInvoice } from "../printInvoice"
import { translatePrintLabel } from "../printLanguage"
import { call } from "@/utils/apiWrapper"
import { printHTML as qzPrintHTML } from "@/utils/qzTray"

describe("local receipt footer", () => {
	const invoice = {
		name: "POS-INV-001",
		company: "Example Company",
		posting_date: "2026-12-01",
		items: [],
		payments: [],
		grand_total: 0,
	}

	it("keeps the thank-you message without displaying vendor branding", () => {
		const html = buildReceiptHTML(invoice)

		expect(html).toContain(translatePrintLabel("Thank you for your business!"))
		expect(html).not.toContain("BrainWise")
		expect(html).not.toContain("nexus.brainwise.me")
	})

	it("preserves a custom invoice footer without adding vendor branding", () => {
		const html = buildReceiptHTML({ ...invoice, footer: "Visit us again" })

		expect(html).toContain("Visit us again")
		expect(html).not.toContain("BrainWise")
	})

	it("does not print partial status when the full payment only differs from rounded total", () => {
		const html = buildReceiptHTML({
			...invoice,
			status: "Partly Paid",
			grand_total: 3247.95,
			rounded_total: 3248,
			rounding_adjustment: 0.05,
			paid_amount: 3247.95,
			outstanding_amount: 0,
			payments: [{ mode_of_payment: "Cash", amount: 3247.95 }],
		})

		expect(html).not.toContain(translatePrintLabel("PARTIAL PAYMENT"))
	})

	it("prints partial status when a positive balance remains", () => {
		const html = buildReceiptHTML({
			...invoice,
			status: "Partly Paid",
			grand_total: 100,
			paid_amount: 60,
			outstanding_amount: 40,
			payments: [{ mode_of_payment: "Cash", amount: 60 }],
		})

		expect(html).toContain(translatePrintLabel("PARTIAL PAYMENT"))
	})

	it("prints the buyer tax details for a type 32 receipt at the RFCE threshold", () => {
		const html = buildReceiptHTML({
			...invoice,
			dgii_ecf_type: "32",
			grand_total: 250000,
			customer_name: "Compañía de Prueba",
			tax_id: "101010101",
		})

		expect(html).toContain("Compañía de Prueba")
		expect(html).toContain("101010101")
	})

	it("prints the effective item rate when the list price is stale and there is no discount", () => {
		const html = buildReceiptHTML({
			...invoice,
			items: [
				{
					item_name: "Changed-price item",
					qty: 2,
					price_list_rate: 1500,
					rate: 200000,
					discount_amount: 0,
				},
			],
			grand_total: 400000,
		})

		expect(html).toContain("2 × 200,000.00")
		expect(html).toContain("400,000.00</strong>")
		expect(html).not.toContain("1,500.00")
	})

	it("prints the total discount across all units", () => {
		const html = buildReceiptHTML({
			...invoice,
			items: [
				{
					item_name: "Discounted item",
					qty: 2,
					price_list_rate: 1500,
					rate: 1450,
					discount_amount: 50,
					discount_percentage: 3.33,
				},
			],
			grand_total: 2900,
		})

		expect(html).toContain("2 × 1,500.00")
		expect(html).toContain("3,000.00</strong>")
		expect(html).toContain("Discount (3.33%):</span><span>-100.00</span>")
	})

	it("prints credit-note line discounts in positive total amounts", () => {
		const html = buildReceiptHTML({
			...invoice,
			is_return: 1,
			dgii_ecf_type: "34",
			items: [
				{
					item_name: "Returned item",
					qty: -2,
					rate: -1450,
					discount_amount: -50,
					discount_percentage: 3.33,
				},
			],
			grand_total: -2900,
		})

		expect(html).toContain("Discount (3.33%):</span><span>100.00</span>")
	})

	it("prints e-CF credit-note monetary values as positive without changing invoice data", () => {
		const creditNote = {
			...invoice,
			is_return: 1,
			dgii_ecf_type: "34",
			items: [{ item_name: "Returned item", qty: -1, rate: 1350, discount_amount: -100 }],
			grand_total: -1593,
			total_taxes_and_charges: -243,
			taxes: [{ description: "ITBIS", rate: 18, tax_amount: -243 }],
			discount_amount: -100,
			payments: [{ mode_of_payment: "Cash", amount: -1593 }],
			paid_amount: -1593,
			outstanding_amount: -1593,
		}
		const html = buildReceiptHTML(creditNote)

		expect(html).toContain("1 × 1,350.00")
		expect(html).toContain("1,350.00</strong>")
		expect(html).toContain("ITBIS (18%):</span><span>243.00")
		expect(html).toContain("1,593.00")
		expect(html).not.toContain("-1,350.00")
		expect(html).not.toContain("-1,593.00")
		expect(creditNote.grand_total).toBe(-1593)
		expect(creditNote.items[0].qty).toBe(-1)
	})
})

describe("compact invoice printing", () => {
	it("uses the local 80 mm receipt for browser printing", async () => {
		const printWindow = {
			document: { write: vi.fn(), close: vi.fn() },
			print: vi.fn(),
			onload: null,
		}
		const open = vi.spyOn(window, "open").mockReturnValue(printWindow)

		await printInvoice({
			name: "ACC-SINV-001",
			items: [{ item_name: "Test item", qty: 1, rate: 100 }],
			grand_total: 100,
		})

		expect(open).toHaveBeenCalledWith("", "_blank", "width=350,height=600")
		expect(printWindow.document.write).toHaveBeenCalledWith(
			expect.stringContaining("@page { size: 80mm auto; margin: 0; }")
		)
		open.mockRestore()
	})

	it("fetches and prints history invoices with the local 80 mm receipt", async () => {
		const invoice = {
			name: "ACC-SINV-002",
			items: [{ item_name: "Test item", qty: 1, rate: 100 }],
			grand_total: 100,
		}
		const printWindow = {
			document: { write: vi.fn(), close: vi.fn() },
			print: vi.fn(),
			onload: null,
		}
		vi.mocked(call).mockReset().mockResolvedValue(invoice)
		const open = vi.spyOn(window, "open").mockReturnValue(printWindow)

		await printInvoiceByName(invoice.name)

		expect(call).toHaveBeenCalledWith("pos_next.api.invoices.get_invoice", {
			invoice_name: invoice.name,
		})
		expect(open).toHaveBeenCalledWith("", "_blank", "width=350,height=600")
		expect(printWindow.document.write).toHaveBeenCalledWith(
			expect.stringContaining("@page { size: 80mm auto; margin: 0; }")
		)
		open.mockRestore()
	})

	it("uses the local 80 mm receipt for silent printing", async () => {
		const invoice = {
			name: "ACC-SINV-002",
			items: [{ item_name: "Test item", qty: 1, rate: 100 }],
			grand_total: 100,
		}
		vi.mocked(call).mockReset().mockResolvedValue(invoice)
		vi.mocked(qzPrintHTML).mockReset().mockResolvedValue(undefined)

		await silentPrintInvoice(invoice.name)

		expect(call).toHaveBeenCalledWith("pos_next.api.invoices.get_invoice", {
			invoice_name: invoice.name,
		})
		expect(qzPrintHTML).toHaveBeenCalledWith(
			expect.stringContaining("@page { size: 80mm auto; margin: 0; }"),
			undefined,
			{ width: 80 }
		)
	})

	it("applies the selected 58 mm width to browser and silent printing", async () => {
		const invoice = {
			name: "ACC-SINV-003",
			items: [{ item_name: "Test item", qty: 1, rate: 100 }],
			grand_total: 100,
		}
		const printWindow = {
			document: { write: vi.fn(), close: vi.fn() },
			print: vi.fn(),
			onload: null,
		}
		const open = vi.spyOn(window, "open").mockReturnValue(printWindow)
		await printInvoice(invoice, 58)
		expect(printWindow.document.write).toHaveBeenCalledWith(
			expect.stringContaining("@page { size: 58mm auto; margin: 0; }")
		)
		open.mockRestore()

		vi.mocked(call).mockReset().mockResolvedValue(invoice)
		vi.mocked(qzPrintHTML).mockReset().mockResolvedValue(undefined)
		await silentPrintInvoice(invoice.name, 58)
		expect(qzPrintHTML).toHaveBeenCalledWith(
			expect.stringContaining("@page { size: 58mm auto; margin: 0; }"),
			undefined,
			{ width: 58 }
		)
	})
})