/**
 * POS quotation browsing and conversion actions.
 * @vitest-environment jsdom
 */
import { DOMWrapper, flushPromises, mount } from "@vue/test-utils"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

const { callMock, showErrorMock } = vi.hoisted(() => ({
	callMock: vi.fn(),
	showErrorMock: vi.fn(),
}))

vi.mock("@/utils/apiWrapper", () => ({ call: callMock }))
vi.mock("@/composables/useToast", () => ({
	useToast: () => ({ showError: showErrorMock }),
}))
vi.mock("@/utils/translation", () => ({
	__: (text, replacements) =>
		replacements
			? text.replace(/\{(\d+)\}/g, (match, key) => replacements[key] ?? match)
			: text,
}))
vi.mock("@/utils/printLanguage", () => ({ getPrintLanguage: () => "es" }))
vi.mock("frappe-ui", () => ({
	FeatherIcon: { template: "<i />" },
}))

import QuotationManagement from "../QuotationManagement.vue"

const quotationRow = {
	name: "QTN-0001",
	transaction_date: "2026-12-10",
	creation: "2026-12-10 14:30:00",
	grand_total: 1250,
	currency: "DOP",
	customer: "CUST-001",
	customer_name: "Cliente de prueba",
}

const quotationDetail = {
	...quotationRow,
	valid_till: "2027-01-09",
	status: "Open",
	total: 1250,
	items: [
		{
			name: "ROW-1",
			item_code: "ITEM-001",
			item_name: "Artículo de prueba",
			qty: 2,
			uom: "Unidad",
			rate: 625,
			amount: 1250,
		},
	],
}

const mountedWrappers = []

const dialogElement = (selector) =>
	new DOMWrapper(document.body.querySelector(selector))

afterEach(() => {
	for (const wrapper of mountedWrappers.splice(0)) {
		wrapper.unmount()
	}
	vi.restoreAllMocks()
})

const mountScreen = (props = {}) => {
	const wrapper = mount(QuotationManagement, {
		props: {
			modelValue: true,
			posProfile: "POS Profile",
			currency: "DOP",
			...props,
		},
		attachTo: document.body,
	})
	mountedWrappers.push(wrapper)
	return wrapper
}

describe("QuotationManagement", () => {
	beforeEach(() => {
		callMock.mockReset()
		showErrorMock.mockReset()
		callMock.mockImplementation((method) =>
			Promise.resolve(
				method.endsWith("get_quotation_detail")
					? quotationDetail
					: method.endsWith("delete_quotation")
						? { name: quotationRow.name, status: "Cancelled" }
					: [quotationRow],
			),
		)
	})

	it("shows quotation number, customer, date, time and amount in the list", async () => {
		const wrapper = mountScreen()
		await flushPromises()

		expect(
			dialogElement('[data-testid="quotation-row-QTN-0001"]').text(),
		).toContain("Cliente de prueba")
		expect(
			dialogElement('[data-testid="quotation-management"]').text(),
		).toContain("QTN-0001")
		expect(
			dialogElement('[data-testid="quotation-management"]').text(),
		).toContain("2026")
		expect(
			dialogElement('[data-testid="quotation-management"]').text(),
		).toContain("1,250")
	})

	it("teleports the responsive screen to the body and fills the viewport", async () => {
		const wrapper = mountScreen()
		await flushPromises()

		const dialog = dialogElement('[data-testid="quotation-management"]')
		expect(dialog.element.parentElement).toBe(document.body)
		expect(dialog.classes()).toContain("quotation-management-screen")
		expect(dialog.attributes("aria-modal")).toBe("true")
		expect(dialog.find("header").classes()).toContain("quotation-management-header")
		expect(dialog.find("main").classes()).toContain("quotation-management-main")
		expect(dialog.find("main").classes()).toContain("w-full")
	})

	it("opens details, emits conversion, and can return to the list", async () => {
		const wrapper = mountScreen()
		await flushPromises()

		await dialogElement('[data-testid="quotation-row-QTN-0001"]').trigger(
			"click",
		)
		await flushPromises()
		expect(
			dialogElement('[data-testid="quotation-management"]').text(),
		).toContain("Artículo de prueba")
		expect(dialogElement('[data-testid="quotation-print"]').text()).toContain(
			"Print quotation",
		)
		expect(dialogElement('[data-testid="quotation-convert"]').exists()).toBe(
			true,
		)

		await dialogElement('[data-testid="quotation-convert"]').trigger("click")
		expect(wrapper.emitted("convert-quotation")).toEqual([[quotationDetail]])

		await dialogElement('[data-testid="quotation-detail-back"]').trigger(
			"click",
		)
		expect(
			dialogElement('[data-testid="quotation-management"]').text(),
		).toContain("Available quotations")
	})

	it("opens the selected quotation in Frappe print view", async () => {
		const printWindow = {}
		const openSpy = vi.spyOn(window, "open").mockReturnValue(printWindow)
		mountScreen()
		await flushPromises()

		await dialogElement('[data-testid="quotation-row-QTN-0001"]').trigger(
			"click",
		)
		await flushPromises()
		await dialogElement('[data-testid="quotation-print"]').trigger("click")

		const [url, target, features] = openSpy.mock.calls[0]
		const params = new URL(url, "http://localhost").searchParams
		expect(url).toContain("/printview?")
		expect(params.get("doctype")).toBe("Quotation")
		expect(params.get("name")).toBe("QTN-0001")
		expect(params.get("_lang")).toBe("es")
		expect(params.get("trigger_print")).toBe("1")
		expect(target).toBe("_blank")
		expect(features).toContain("width=800")
	})

	it("opens the native ERPNext quotation form from the list without opening details", async () => {
		const editWindow = {}
		const openSpy = vi.spyOn(window, "open").mockReturnValue(editWindow)
		mountScreen()
		await flushPromises()

		await dialogElement('[data-testid="quotation-edit-QTN-0001"]').trigger("click")

		expect(openSpy).toHaveBeenCalledWith("/app/quotation/QTN-0001", "_blank")
		expect(callMock).not.toHaveBeenCalledWith(
			"pos_next.api.quotations.get_quotation_detail",
			expect.anything(),
		)
	})

	it("shows an error when the browser blocks the print window", async () => {
		vi.spyOn(window, "open").mockReturnValue(null)
		mountScreen()
		await flushPromises()
		await dialogElement('[data-testid="quotation-row-QTN-0001"]').trigger(
			"click",
		)
		await flushPromises()

		await dialogElement('[data-testid="quotation-print"]').trigger("click")

		expect(showErrorMock).toHaveBeenCalledWith(
			"Allow pop-ups for this site and retry.",
		)
	})

	it("does not delete a quotation unless the user confirms", async () => {
		const confirmSpy = vi.spyOn(window, "confirm").mockReturnValue(false)
		mountScreen()
		await flushPromises()
		await dialogElement('[data-testid="quotation-row-QTN-0001"]').trigger(
			"click",
		)
		await flushPromises()

		await dialogElement('[data-testid="quotation-delete"]').trigger("click")

		expect(confirmSpy).toHaveBeenCalledWith(
			"Delete quotation QTN-0001? It will be cancelled and retained in ERPNext for audit.",
		)
		expect(callMock).not.toHaveBeenCalledWith(
			"pos_next.api.quotations.delete_quotation",
			expect.anything(),
		)
	})

	it("deletes a quotation after confirmation and refreshes the list", async () => {
		vi.spyOn(window, "confirm").mockReturnValue(true)
		let quotationDeleted = false
		callMock.mockImplementation((method) => {
			if (method.endsWith("get_quotation_detail")) return Promise.resolve(quotationDetail)
			if (method.endsWith("delete_quotation")) {
				quotationDeleted = true
				return Promise.resolve({ name: quotationRow.name, status: "Cancelled" })
			}
			return Promise.resolve(quotationDeleted ? [] : [quotationRow])
		})
		mountScreen()
		await flushPromises()
		await dialogElement('[data-testid="quotation-row-QTN-0001"]').trigger(
			"click",
		)
		await flushPromises()

		await dialogElement('[data-testid="quotation-delete"]').trigger("click")
		await flushPromises()

		expect(callMock).toHaveBeenCalledWith(
			"pos_next.api.quotations.delete_quotation",
			{ quotation_name: "QTN-0001", pos_profile: "POS Profile" },
		)
		expect(
			dialogElement('[data-testid="quotation-management"]').text(),
		).toContain("No available quotations")
	})

	it("does not delete a quotation from the list unless the user confirms", async () => {
		const confirmSpy = vi.spyOn(window, "confirm").mockReturnValue(false)
		mountScreen()
		await flushPromises()

		await dialogElement('[data-testid="quotation-delete-QTN-0001"]').trigger("click")

		expect(confirmSpy).toHaveBeenCalledWith(
			"Delete quotation QTN-0001? It will be cancelled and retained in ERPNext for audit.",
		)
		expect(callMock).not.toHaveBeenCalledWith(
			"pos_next.api.quotations.delete_quotation",
			expect.anything(),
		)
		expect(callMock).not.toHaveBeenCalledWith(
			"pos_next.api.quotations.get_quotation_detail",
			expect.anything(),
		)
	})

	it("deletes a quotation from the list and refreshes without opening details", async () => {
		vi.spyOn(window, "confirm").mockReturnValue(true)
		let quotationDeleted = false
		callMock.mockImplementation((method) => {
			if (method.endsWith("get_quotation_detail")) return Promise.resolve(quotationDetail)
			if (method.endsWith("delete_quotation")) {
				quotationDeleted = true
				return Promise.resolve({ name: quotationRow.name, status: "Cancelled" })
			}
			return Promise.resolve(quotationDeleted ? [] : [quotationRow])
		})
		mountScreen()
		await flushPromises()

		await dialogElement('[data-testid="quotation-delete-QTN-0001"]').trigger("click")
		await flushPromises()

		expect(callMock).toHaveBeenCalledWith(
			"pos_next.api.quotations.delete_quotation",
			{ quotation_name: "QTN-0001", pos_profile: "POS Profile" },
		)
		expect(callMock).not.toHaveBeenCalledWith(
			"pos_next.api.quotations.get_quotation_detail",
			expect.anything(),
		)
		expect(
			dialogElement('[data-testid="quotation-management"]').text(),
		).toContain("No available quotations")
	})

	it("emits the create action and closes from the close button", async () => {
		const wrapper = mountScreen()
		await flushPromises()

		const createButton = dialogElement('[data-testid="quotation-create"]')
		const closeButton = dialogElement('[data-testid="quotation-close"]')
		expect(createButton.classes()).toContain("quotation-create-button")
		expect(createButton.text()).toContain("Create quotation")
		expect(closeButton.classes()).toContain("quotation-close-button")
		expect(closeButton.text()).toContain("Close")

		await createButton.trigger("click")
		expect(wrapper.emitted("create-quotation")).toHaveLength(1)

		await closeButton.trigger("click")
		expect(wrapper.emitted("update:modelValue")).toEqual([[false]])
	})

	it("shows visible create and close actions when the quotation list is empty", async () => {
		callMock.mockResolvedValue([])
		const wrapper = mountScreen()
		await flushPromises()

		const createButton = dialogElement('[data-testid="quotation-empty-create"]')
		const closeButton = dialogElement('[data-testid="quotation-empty-close"]')
		expect(createButton.text()).toContain("Create quotation")
		expect(createButton.classes()).toContain("quotation-empty-create-button")
		expect(createButton.attributes("style")).toContain("background-color")
		expect(closeButton.text()).toContain("Close")
		expect(closeButton.classes()).toContain("quotation-empty-close-button")

		await createButton.trigger("click")
		expect(wrapper.emitted("create-quotation")).toHaveLength(1)
		await closeButton.trigger("click")
		expect(wrapper.emitted("update:modelValue")).toEqual([[false]])
	})

	it("closes when Escape is pressed", async () => {
		const wrapper = mountScreen()
		await flushPromises()

		window.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }))
		expect(wrapper.emitted("update:modelValue")).toEqual([[false]])
	})

	it("does not request quotations when offline", async () => {
		const wrapper = mountScreen({ isOffline: true })
		await flushPromises()

		expect(
			dialogElement('[data-testid="quotation-management"]').text(),
		).toContain("Connect to the internet to load quotations")
		expect(
			dialogElement('[data-testid="quotation-create"]').attributes("disabled"),
		).toBeDefined()
		expect(callMock).not.toHaveBeenCalled()
	})
})
