/**
 * Product descriptions are rendered safely and can be added from the detail dialog.
 * @vitest-environment jsdom
 */
import { mount } from "@vue/test-utils";
import { describe, expect, it, vi } from "vitest";
import ItemDescriptionDialog from "../ItemDescriptionDialog.vue";

vi.hoisted(() => {
	globalThis.__ = (text) => text;
});

vi.mock("frappe-ui", () => ({
	Dialog: { template: "<div><slot name='body-content' /><slot name='actions' /></div>" },
}));

const mountDialog = (props = {}) =>
	mount(ItemDescriptionDialog, {
		props: {
			modelValue: true,
			item: { item_code: "ITEM-1", item_name: "Sample item", description: "Details" },
			...props,
		},
		global: { mocks: { __: globalThis.__ } },
	});

describe("ItemDescriptionDialog", () => {
	it("renders the complete description as sanitized HTML", () => {
		const wrapper = mountDialog({
			item: {
				item_code: "ITEM-1",
				item_name: "Sample item",
				description: [
					'<p>Full <strong>details</strong>',
					'<img src="x" onerror="alert(1)">',
					"<script>alert(1)</script></p>",
				].join(""),
			},
		});

		const description = wrapper.find(".description-content");
		expect(description.text()).toContain("Full details");
		expect(description.html()).not.toContain("onerror");
		expect(description.html()).not.toContain("<script");
	});

	it("emits the selected item when add to cart is clicked", async () => {
		const item = { item_code: "ITEM-1", item_name: "Sample item", description: "Details" };
		const wrapper = mountDialog({ item });

		await wrapper.get("button.pos-btn-primary").trigger("click");

		expect(wrapper.emitted("add-item")).toEqual([[item]]);
	});

	it("shows a fallback when the item has no description", () => {
		const wrapper = mountDialog({ item: { item_code: "ITEM-1", item_name: "Sample item" } });

		expect(wrapper.text()).toContain("No description available for this item.");
	});
});