/**
 * Offline shift warning is shown only while the POS is disconnected.
 * @vitest-environment jsdom
 */
import { mount } from "@vue/test-utils";
import { describe, expect, it, vi } from "vitest";

vi.mock("@/utils/translation", () => ({ __: (text) => text }));

import OfflineShiftWarning from "../OfflineShiftWarning.vue";

describe("OfflineShiftWarning", () => {
	it("warns that offline invoices may not register without an open shift", () => {
		const wrapper = mount(OfflineShiftWarning, { props: { isOffline: true } });

		expect(wrapper.get('[data-testid="offline-shift-warning"]').attributes("role")).toBe("alert");
		expect(wrapper.text()).toContain("Offline invoice shift warning");
		expect(wrapper.text()).toContain("An offline invoice may not be registered");
	});

	it("does not render the warning while connected", async () => {
		const wrapper = mount(OfflineShiftWarning, { props: { isOffline: true } });

		await wrapper.setProps({ isOffline: false });

		expect(wrapper.find('[data-testid="offline-shift-warning"]').exists()).toBe(false);
	});
});