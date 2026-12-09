/**
 * DGII lookup and registry actions stay visible in the payment dialog.
 * @vitest-environment jsdom
 */
import { mount } from "@vue/test-utils"
import { describe, expect, it, vi } from "vitest"

vi.mock("@/utils/translation", () => ({ __: (text) => text }))

import DgiiRegistryActions from "../DgiiRegistryActions.vue"

const mountActions = (props = {}) =>
	mount(DgiiRegistryActions, {
		props,
	})

describe("DgiiRegistryActions", () => {
	it("renders the RNC field and both actions when a lookup is optional", () => {
		const wrapper = mountActions({
			canUpdateRegistry: true,
			requiresTaxpayer: false,
		})

		expect(wrapper.get('[data-testid="dgii-tax-id-input"]').exists()).toBe(true)
		expect(wrapper.get('[data-testid="dgii-lookup-button"]').isVisible()).toBe(true)
		expect(wrapper.get('[data-testid="dgii-update-button"]').isVisible()).toBe(true)
		expect(wrapper.get('[data-testid="dgii-update-button"]').element.disabled).toBe(false)
	})

	it("keeps both labeled actions visible when registry updates are unauthorized", () => {
		const wrapper = mountActions({ canUpdateRegistry: false, updateDisabled: true })

		const lookupButton = wrapper.get('[data-testid="dgii-lookup-button"]')
		const updateButton = wrapper.get('[data-testid="dgii-update-button"]')

		expect(lookupButton.text()).toBe("Validate RNC/Cédula")
		expect(lookupButton.element.classList).toContain("dgii-lookup-button")
		expect(lookupButton.get("svg").attributes("aria-hidden")).toBe("true")
		expect(wrapper.get('[data-testid="dgii-update-button"]').text()).toBe("Download DGII list")
		expect(lookupButton.element.disabled).toBe(false)
		expect(updateButton.element.disabled).toBe(true)
		expect(updateButton.element.style.background).toContain("linear-gradient")
		expect(updateButton.element.style.color).toBe("rgb(255, 255, 255)")
		expect(updateButton.element.style.fontWeight).toBe("700")
		expect(updateButton.classes()).toContain("shadow-md")
		expect(updateButton.get("svg").attributes("aria-hidden")).toBe("true")
	})

	it("shows the update label for an imported registry and emits both actions", async () => {
		const wrapper = mountActions({ canUpdateRegistry: true, registryAvailable: true })

		expect(wrapper.get('[data-testid="dgii-update-button"]').text()).toBe("Update DGII list")
		await wrapper.get('[data-testid="dgii-lookup-button"]').trigger("click")
		await wrapper.get('[data-testid="dgii-update-button"]').trigger("click")

		expect(wrapper.emitted("lookup")).toHaveLength(1)
		expect(wrapper.emitted("update")).toHaveLength(1)
	})
})