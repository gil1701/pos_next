/** Forced item searches bypass stale cached descriptions and use server results. */
import { createPinia, setActivePinia } from "pinia";
import { beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({
	call: vi.fn(),
	searchCachedItems: vi.fn(),
	cacheItems: vi.fn(),
}));

vi.mock("@/utils/apiWrapper", () => ({ call: mocks.call }));
vi.mock("@/utils/offline", () => ({ isOffline: () => false }));
vi.mock("@/utils/offline/items", () => ({ updateItemBatchSerialData: vi.fn() }));
vi.mock("@/utils/offline/workerClient", () => ({
	offlineWorker: new Proxy(
		{
			searchCachedItems: mocks.searchCachedItems,
			cacheItems: mocks.cacheItems,
		},
		{ get: (target, key) => target[key] || vi.fn(async () => null) }
	),
}));
vi.mock("@/utils/performanceConfig", () => ({
	performanceConfig: {
		get: (key) => ({ searchBatchSize: 50, searchDebounce: 0 })[key],
	},
}));
vi.mock("@/utils/logger", () => ({
	logger: { create: () => new Proxy({}, { get: () => vi.fn() }) },
}));
vi.mock("frappe-ui", () => ({ createResource: () => ({ reload: vi.fn() }) }));
vi.mock("../stock", () => ({ useStockStore: () => ({ init: vi.fn(), update: vi.fn() }) }));
vi.mock("../posSettings", () => ({ usePOSSettingsStore: () => ({ showVariantsAsItems: false }) }));
vi.mock("../posShift", () => ({ usePOSShiftStore: () => ({ profileWarehouse: null }) }));
vi.mock("@/composables/useRealtimePosProfile", () => ({
	useRealtimePosProfile: () => ({ onPosProfileUpdate: vi.fn() }),
}));

const { useItemSearchStore } = await import("../itemSearch");

describe("item search refresh", () => {
	beforeEach(() => {
		setActivePinia(createPinia());
		mocks.call.mockReset();
		mocks.searchCachedItems.mockReset();
		mocks.cacheItems.mockReset().mockResolvedValue(undefined);
	});

	it("uses fresh server description instead of cached search results", async () => {
		const staleItem = { item_code: "65-00113", description: "Old description" };
		const freshItem = { item_code: "65-00113", description: "Updated description" };
		mocks.searchCachedItems.mockResolvedValue([staleItem]);
		mocks.call.mockResolvedValue({ message: [freshItem] });

		const store = useItemSearchStore();
		store.posProfile = "POS Profile";

		const results = await store.searchItems("65-00113", true);

		expect(mocks.searchCachedItems).not.toHaveBeenCalled();
		expect(results).toEqual([freshItem]);
		expect(store.searchResults).toEqual([freshItem]);
	});
});