/**
 * @vitest-environment jsdom
 */
import { mount, flushPromises } from "@vue/test-utils"
import { beforeEach, describe, expect, it, vi } from "vitest"

const { closingDataSubmit } = vi.hoisted(() => {
	const data = {
		pos_profile: "POSNEXT",
		period_start_date: "2026-12-05 08:00:00",
		grand_total: 100,
		sales_total: 100,
		sales_count: 1,
		returns_count: 0,
		pos_transactions: [
			{
				sales_invoice: "ACC-SINV-2026-00001",
				posting_date: "2026-12-05",
				posting_time: "09:30:00",
				grand_total: 100,
				customer: "Customer A",
				is_return: 0,
				collected_amount: 100,
				outstanding_amount: 0,
			},
		],
		pos_supplier_payments: [
			{
				payment_entry: "ACC-PAY-00001",
				purchase_invoice: "ACC-PINV-2026-00001 / A",
				supplier: "Supplier A",
				mode_of_payment: "Cash",
				amount: 50,
			},
		],
		supplier_payments_count: 1,
		supplier_payments_total: 50,
		payment_reconciliation: [],
		taxes: [],
		pos_expenses: [
			{
				journal_entry: "ACC-JV-2026-00078",
				expense_category: "Administrative Expense",
				expense_account: "5201 - ADMIN EXPENSE",
				amount: 1000,
				cashier: "Administrator",
				remarks: "Cash purchase",
			},
		],
		expenses_count: 1,
		pos_payments: [],
	}
	return { closingDataSubmit: vi.fn(async () => structuredClone(data)) }
})

vi.mock("frappe-ui", () => ({
	Button: { template: "<button><slot /></button>" },
	Dialog: {
		props: ["modelValue", "options"],
		template: "<div><slot name='body-content' /><slot name='actions' /></div>",
	},
	FeatherIcon: { template: "<span />" },
	Input: { template: "<input />" },
}))

vi.mock("@/composables/useShift", async () => {
	const { ref } = await import("vue")
	return {
		shiftState: ref({ _initialElapsedMs: 0, _receivedAt: Date.now() }),
		useShift: () => ({
			getClosingShiftData: { loading: false, submit: closingDataSubmit },
			submitClosingShift: { loading: false, submit: vi.fn() },
		}),
	}
})

vi.mock("@/composables/useFormatters", () => ({
	useFormatters: () => ({
		formatCurrency: (value) => String(value ?? 0),
		formatQuantity: (value) => String(value ?? 0),
		formatDateTime: (value) => String(value ?? ""),
		formatDate: (value) => String(value ?? ""),
		formatTime: (value) => String(value ?? ""),
	}),
}))

vi.mock("@/composables/useToast", () => ({
	useToast: () => ({ showSuccess: vi.fn(), showWarning: vi.fn() }),
}))

vi.mock("@/stores/posSettings", async () => {
	const { ref } = await import("vue")
	return {
		usePOSSettingsStore: () => ({ hideExpectedAmount: ref(false), reloadSettings: vi.fn() }),
	}
})

vi.mock("@/stores/posShift", () => ({
	usePOSShiftStore: () => ({ shiftTimerPaused: false }),
}))

vi.mock("pinia", () => ({
	storeToRefs: (store) => ({ hideExpectedAmount: store.hideExpectedAmount }),
}))

vi.mock("@/utils/printEod", () => ({
	printEODReport: vi.fn(),
	printEODReportInBrowser: vi.fn(),
}))

vi.mock("../common/TranslatedHTML.vue", () => ({ default: { template: "<div />" } }))

import ShiftClosingDialog from "../ShiftClosingDialog.vue"

const t = (source, values) =>
	values ? source.replace(/\{(\d+)\}/g, (_, index) => values[index] ?? "") : source

describe("ShiftClosingDialog document navigation", () => {
	beforeEach(() => {
		closingDataSubmit.mockClear()
		globalThis.__ = t
	})

	it("opens sales in POS and links supplier invoices and POS cash expenses", async () => {
		const wrapper = mount(ShiftClosingDialog, {
			props: { modelValue: false, openingShift: "POS-OPEN-00001" },
			global: { mocks: { __: t } },
		})

		await wrapper.setProps({ modelValue: true })
		await flushPromises()

		const invoiceButtons = wrapper
			.findAll("button")
			.filter((button) => button.text() === "ACC-SINV-2026-00001")
		expect(invoiceButtons.length).toBeGreaterThan(0)
		await invoiceButtons[0].trigger("click")
		expect(wrapper.emitted("view-invoice")).toEqual([[{ name: "ACC-SINV-2026-00001" }]])

		const supplierInvoiceLink = wrapper.find(
			'a[href="/app/purchase-invoice/ACC-PINV-2026-00001%20%2F%20A"]'
		)
		expect(supplierInvoiceLink.exists()).toBe(true)
		expect(supplierInvoiceLink.attributes("target")).toBe("_blank")
		expect(supplierInvoiceLink.attributes("rel")).toContain("noopener")

		const journalEntryLink = wrapper.find(
			'a[href="/app/journal-entry/ACC-JV-2026-00078"]'
		)
		expect(journalEntryLink.exists()).toBe(true)
		expect(journalEntryLink.attributes("target")).toBe("_blank")
		expect(journalEntryLink.attributes("rel")).toContain("noopener")
		wrapper.unmount()
	})
})