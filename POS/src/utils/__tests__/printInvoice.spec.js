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

import { call } from "@/utils/apiWrapper"
import {
	buildReceiptDocumentHTML,
	buildReceiptHTML,
	getInvoicePrintFilename,
	printInvoice,
} from "../printInvoice"
import { translatePrintLabel } from "../printLanguage"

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

	it("prints each item's tax between its rate and line total", () => {
		const html = buildReceiptHTML({
			...invoice,
			items: [
				{
					name: "row-1",
					item_code: "SKU-1",
					item_name: "Taxed item",
					qty: 1,
					rate: 1000,
					amount: 1000,
				},
			],
			taxes: [
				{
					description: "ITBIS",
					account_head: "ITBIS - C",
					rate: 16,
					tax_amount: 160,
					item_wise_tax_detail: JSON.stringify({ "SKU-1": [16, 160] }),
				},
			],
			total_taxes_and_charges: 160,
			grand_total: 1160,
		})

		const ratePosition = html.indexOf("1 × 1,000.00")
		const itemTaxPosition = html.indexOf('class="item-tax">160.00')
		const lineTotalPosition = html.indexOf("<strong>1,000.00</strong>")
		expect(ratePosition).toBeGreaterThanOrEqual(0)
		expect(ratePosition).toBeLessThan(itemTaxPosition)
		expect(itemTaxPosition).toBeLessThan(lineTotalPosition)
		expect(html).toContain("Subtotal:</span><span>160.00</span><span>1,000.00</span>")
		expect(html).toContain("ITBIS @ (16%):")
	})

	it("adds readable spacing between tax and line-total columns", () => {
		const html = buildReceiptDocumentHTML(invoice)

		expect(html).toMatch(/\.item-details\s*\{[^}]*column-gap:\s*12px/s)
		expect(html).toMatch(/\.item-details > :last-child\s*\{[^}]*text-align:\s*right[^}]*white-space:\s*nowrap/s)
		expect(html).toMatch(/\.subtotal-row\s*\{[^}]*column-gap:\s*12px/s)
		expect(html).toMatch(/\.subtotal-row > :nth-child\(2\)[^{]*\{[^}]*text-align:\s*right[^}]*white-space:\s*nowrap/s)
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
		expect(html).toContain("ITBIS @ (18%):</span><span>243.00")
		expect(html).toContain("1,593.00")
		expect(html).not.toContain("-1,350.00")
		expect(html).not.toContain("-1,593.00")
		expect(creditNote.grand_total).toBe(-1593)
		expect(creditNote.items[0].qty).toBe(-1)
	})
})

describe("POS invoice PDF filename", () => {
	it("prefers the e-CF number and falls back to the ERPNext invoice name", () => {
		expect(
			getInvoicePrintFilename({ name: "ACC-SINV-2026-00008", dgii_encf: "E310000000061" })
		).toBe("E310000000061")
		expect(getInvoicePrintFilename({ name: "ACC-SINV-2026-00008" })).toBe("ACC-SINV-2026-00008")
		expect(getInvoicePrintFilename({ name: "ACC-SINV-1", dgii_encf: "../E310000000061" })).toBe(
			"E310000000061"
		)
	})

	it("uses the resolved filename as the local receipt document title", () => {
		const html = buildReceiptDocumentHTML({
			name: "ACC-SINV-2026-00008",
			dgii_encf: "E310000000061",
			items: [],
		})

		expect(html).toContain("<title>E310000000061</title>")
	})

	it("resolves the e-CF number and sets the native print page title before printing", async () => {
		let loadHandler
		const printWindow = {
			document: { title: "" },
			location: { href: "" },
			addEventListener: vi.fn((event, handler) => {
				if (event === "load") loadHandler = handler
			}),
			focus: vi.fn(),
			print: vi.fn(),
		}
		vi.stubGlobal("window", { open: vi.fn(() => printWindow) })
		call.mockResolvedValue({ message: "E310000000061" })

		await printInvoice({ name: "ACC-SINV-2026-00008", doctype: "Sales Invoice" })

		expect(call).toHaveBeenCalledWith("pos_next.api.dgii.get_pos_invoice_ecf_number", {
			invoice_name: "ACC-SINV-2026-00008",
		})
		expect(new URL(printWindow.location.href, "http://localhost").searchParams.has("trigger_print")).toBe(
			false
		)
		loadHandler()
		expect(printWindow.document.title).toBe("E310000000061")
		expect(printWindow.print).toHaveBeenCalledOnce()
	})

	it("keeps the ERPNext name when the central API has no e-CF number", async () => {
		let loadHandler
		const printWindow = {
			document: { title: "" },
			location: { href: "" },
			addEventListener: vi.fn((event, handler) => {
				if (event === "load") loadHandler = handler
			}),
			focus: vi.fn(),
			print: vi.fn(),
		}
		vi.stubGlobal("window", { open: vi.fn(() => printWindow) })
		call.mockResolvedValue({ message: null })

		await printInvoice({ name: "ACC-SINV-2026-00008", doctype: "Sales Invoice" })
		loadHandler()

		expect(printWindow.document.title).toBe("ACC-SINV-2026-00008")
	})

	it("keeps the resolved e-CF number when the native print popup is blocked", async () => {
		const fallbackWindow = {
			document: { write: vi.fn(), close: vi.fn() },
		}
		vi.stubGlobal("window", {
			open: vi.fn().mockReturnValueOnce(null).mockReturnValueOnce(fallbackWindow),
		})
		call.mockResolvedValue({ message: "E310000000061" })

		await printInvoice({ name: "ACC-SINV-2026-00008", doctype: "Sales Invoice" })

		expect(fallbackWindow.document.write).toHaveBeenCalledWith(
			expect.stringContaining("<title>E310000000061</title>")
		)
	})
})