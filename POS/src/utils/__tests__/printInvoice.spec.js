import { afterEach, describe, expect, it, vi } from "vitest"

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

import {
	buildReceiptHTML,
	openInvoicePrintWindow,
	printInvoice,
	printInvoiceByName,
	printInvoiceForPOS,
	silentPrintInvoice,
} from "../printInvoice"
import { translatePrintLabel } from "../printLanguage"
import { call } from "@/utils/apiWrapper"
import { offlineWorker } from "@/utils/offline/workerClient"
import { printHTML as qzPrintHTML } from "@/utils/qzTray"

afterEach(() => {
	vi.useRealTimers()
})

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

describe("invoice printing", () => {
	it("uses the shared Frappe receipt format for browser printing", async () => {
		const printWindow = {
			document: { write: vi.fn(), close: vi.fn() },
			print: vi.fn(),
			onload: null,
		}
		const open = vi.spyOn(window, "open").mockReturnValue(printWindow)
		vi.mocked(call).mockReset().mockResolvedValue({
			html: "<style>.receipt { width: 80mm; max-width: 80mm; }</style><div>Complete server receipt</div>",
			style: "@page { size: 80mm auto; margin: 0; } body { width: 80mm; }",
		})

		vi.mocked(qzPrintHTML).mockReset()
		await printInvoiceForPOS({
			name: "ACC-SINV-001",
			items: [{ item_name: "Test item", qty: 1, rate: 100 }],
			grand_total: 100,
		})

		expect(call).toHaveBeenCalledWith(
			"frappe.www.printview.get_html_and_style",
			expect.objectContaining({
				doc: "Sales Invoice",
				name: "ACC-SINV-001",
				print_format: "POS Next Receipt",
				no_letterhead: 1,
			})
		)
		expect(open).toHaveBeenCalledWith("", "_blank", "width=350,height=600")
		expect(qzPrintHTML).not.toHaveBeenCalled()
		const printedHTML = printWindow.document.write.mock.calls[0][0]
		expect(printedHTML).not.toContain("80mm")
		expect(printedHTML).not.toMatch(/@page[^}]*size\s*:/i)
		expect(printedHTML).toContain("width: 100%")
		expect(printedHTML).toContain("Complete server receipt")
		open.mockRestore()
	})

	it("prints into a window reserved synchronously by the user action", async () => {
		const printWindow = {
			document: { write: vi.fn(), close: vi.fn() },
			print: vi.fn(),
			onload: null,
		}
		const open = vi.spyOn(window, "open").mockReturnValue(printWindow)
		const reservedWindow = openInvoicePrintWindow()
		vi.mocked(call).mockReset().mockResolvedValue({
			html: "<div>Reserved receipt</div>",
			style: "",
		})

		await printInvoiceForPOS({ name: "ACC-SINV-RESERVED" }, { printWindow: reservedWindow })

		expect(open).toHaveBeenCalledOnce()
		expect(printWindow.document.write).toHaveBeenCalledWith(
			expect.stringContaining("Reserved receipt")
		)
		open.mockRestore()
	})

	it("opens the printer dialog when the popup load event does not fire", async () => {
		vi.useFakeTimers()
		const printWindow = {
			document: { write: vi.fn(), close: vi.fn() },
			focus: vi.fn(),
			print: vi.fn(),
			onload: null,
			closed: false,
		}
		const open = vi.spyOn(window, "open").mockReturnValue(printWindow)
		vi.mocked(call).mockReset().mockResolvedValue({
			html: "<div>Receipt without load event</div>",
			style: "",
		})

		await printInvoiceForPOS({ name: "ACC-SINV-NO-LOAD" })
		await vi.advanceTimersByTimeAsync(750)

		expect(printWindow.focus).toHaveBeenCalledOnce()
		expect(printWindow.print).toHaveBeenCalledOnce()
		open.mockRestore()
	})

	it("uses QZ Tray only when automatic silent printing is requested", async () => {
		vi.mocked(call).mockReset().mockResolvedValue({
			html: "<div>Automatic receipt</div>",
			style: "",
		})
		vi.mocked(qzPrintHTML).mockReset().mockResolvedValue(undefined)

		await printInvoiceForPOS({ name: "ACC-SINV-AUTO" }, { silent: true })

		expect(qzPrintHTML).toHaveBeenCalledWith(expect.stringContaining("Automatic receipt"))
	})

	it("prints history invoices using the shared Frappe receipt format", async () => {
		const printWindow = {
			document: { write: vi.fn(), close: vi.fn() },
			print: vi.fn(),
			onload: null,
		}
		vi.mocked(call).mockReset().mockResolvedValue({
			html: "<div>History receipt</div>",
			style: "@page { size: 80mm auto; margin: 0; }",
		})
		const open = vi.spyOn(window, "open").mockReturnValue(printWindow)

		await printInvoiceByName("ACC-SINV-002")

		expect(call).toHaveBeenCalledWith(
			"frappe.www.printview.get_html_and_style",
			expect.objectContaining({
				doc: "Sales Invoice",
				name: "ACC-SINV-002",
				print_format: "POS Next Receipt",
			})
		)
		expect(open).toHaveBeenCalledWith("", "_blank", "width=350,height=600")
		const printedHTML = printWindow.document.write.mock.calls[0][0]
		expect(printedHTML).not.toContain("80mm")
		expect(printedHTML).toContain("History receipt")
		open.mockRestore()
	})

	it("uses the shared Frappe receipt format for silent printing", async () => {
		vi.mocked(call).mockReset().mockResolvedValue({
			html: "<div>Silent server receipt</div>",
			style: "@page { size: 80mm auto; margin: 0; }",
		})
		vi.mocked(qzPrintHTML).mockReset().mockResolvedValue(undefined)

		await silentPrintInvoice("ACC-SINV-002")

		expect(call).toHaveBeenCalledWith(
			"frappe.www.printview.get_html_and_style",
			expect.objectContaining({
				doc: "Sales Invoice",
				name: "ACC-SINV-002",
				print_format: "POS Next Receipt",
			})
		)
		expect(qzPrintHTML).toHaveBeenCalledWith(
			expect.stringContaining("Silent server receipt")
		)
		expect(qzPrintHTML.mock.calls[0][0]).not.toContain("80mm")
	})

	it("leaves the paper size to the browser or printer configuration", async () => {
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
		vi.mocked(call).mockReset().mockResolvedValue({
			html: "<div>58 mm browser</div>",
			style: "@page { size: 80mm auto; margin: 0; } body { width: 80mm; }",
		})
		await printInvoice(invoice)
		const browserHTML = printWindow.document.write.mock.calls[0][0]
		expect(browserHTML).not.toContain("80mm")
		expect(browserHTML).not.toMatch(/@page[^}]*size\s*:/i)
		expect(browserHTML).toContain("body { width: 100%; }")
		open.mockRestore()

		vi.mocked(call).mockReset().mockResolvedValue({
			html: "<div>58 mm silent</div>",
			style: "@page { size: 80mm auto; margin: 0; }",
		})
		vi.mocked(qzPrintHTML).mockReset().mockResolvedValue(undefined)
		await silentPrintInvoice(invoice.name)
		expect(qzPrintHTML).toHaveBeenCalledWith(expect.any(String))
		expect(qzPrintHTML.mock.calls[0][0]).not.toContain("80mm")
	})

	it("keeps the local compact template for offline receipts", async () => {
		const printWindow = {
			document: { write: vi.fn(), close: vi.fn() },
			print: vi.fn(),
			onload: null,
		}
		const open = vi.spyOn(window, "open").mockReturnValue(printWindow)
		vi.mocked(call).mockReset()
		vi.mocked(offlineWorker.markOfflineInvoicePrinted).mockResolvedValue(undefined)

		await printInvoice({
			name: "OFFLINE-001",
			company: "Offline Company",
			items: [{ item_name: "Test item", qty: 1, rate: 100 }],
			grand_total: 100,
		})

		expect(call).not.toHaveBeenCalled()
		const printedHTML = printWindow.document.write.mock.calls[0][0]
		expect(printedHTML).not.toContain("80mm")
		expect(printedHTML).toContain("width: 100%")
		open.mockRestore()
	})
})