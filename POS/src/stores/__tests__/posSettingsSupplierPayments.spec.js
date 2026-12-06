import { createPinia, setActivePinia } from "pinia";
import { beforeEach, describe, expect, it, vi } from "vitest";

const { getPreloadedPOSSettings } = vi.hoisted(() => ({
	getPreloadedPOSSettings: vi.fn(),
}));

vi.mock("frappe-ui", () => ({
	createResource: () => ({ submit: vi.fn(), reload: vi.fn() }),
}));
vi.mock("../bootstrap", () => ({
	useBootstrapStore: () => ({ getPreloadedPOSSettings }),
}));

const { usePOSSettingsStore } = await import("../posSettings");

describe("POS supplier payment setting", () => {
	beforeEach(() => {
		setActivePinia(createPinia());
		getPreloadedPOSSettings.mockReset();
	});

	it("enables supplier payments from preloaded POS settings", async () => {
		getPreloadedPOSSettings.mockReturnValue({
			pos_profile: "POSNEXT",
			allow_supplier_payments: 1,
		});

		const store = usePOSSettingsStore();
		await store.loadSettings("POSNEXT");

		expect(store.allowSupplierPayments).toBe(true);
	});

	it("keeps supplier payments disabled when the profile setting is off", async () => {
		getPreloadedPOSSettings.mockReturnValue({
			pos_profile: "POSNEXT",
			allow_supplier_payments: 0,
		});

		const store = usePOSSettingsStore();
		await store.loadSettings("POSNEXT");

		expect(store.allowSupplierPayments).toBe(false);
	});
});