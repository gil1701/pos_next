import { createPinia, setActivePinia } from "pinia";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("frappe-ui", () => ({
	createResource: () => ({ submit: vi.fn(), reload: vi.fn() }),
}));
vi.mock("../bootstrap", () => ({
	useBootstrapStore: () => ({ getPreloadedPOSSettings: () => null }),
}));

const { usePOSSettingsStore } = await import("../posSettings");

describe("POS e-CF settings default", () => {
	beforeEach(() => {
		setActivePinia(createPinia());
	});

	it("stays disabled by default, when unset, and after reset", () => {
		const store = usePOSSettingsStore();

		expect(store.enableElectronicInvoicing).toBe(false);
		store.settings.enable_electronic_invoicing = null;
		expect(store.enableElectronicInvoicing).toBe(false);
		store.resetSettings();
		expect(store.enableElectronicInvoicing).toBe(false);
	});

	it("enables e-CF only when settings explicitly allow it", () => {
		const store = usePOSSettingsStore();

		store.settings.enable_electronic_invoicing = 1;
		expect(store.enableElectronicInvoicing).toBe(true);
	});
});