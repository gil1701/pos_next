/** A restored connection notifies the POS after syncing queued documents. */
/** @vitest-environment jsdom */
import { createPinia, setActivePinia } from "pinia";
import { beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({
	listeners: [],
	syncOfflineInvoices: vi.fn(async () => ({ success: 1, failed: 0, skipped: 0, errors: [] })),
	syncOfflineExpenses: vi.fn(async () => ({ success: 0, failed: 0, skipped: 0, errors: [] })),
}));

vi.mock("@/utils/apiWrapper", () => ({ call: vi.fn(async () => null) }));
vi.mock("@/composables/useToast", () => ({
	useToast: () => ({ showSuccess: vi.fn(), showError: vi.fn(), showWarning: vi.fn() }),
}));
vi.mock("@/utils/logger", () => ({
	logger: { create: () => new Proxy({}, { get: () => vi.fn() }) },
}));
vi.mock("@/utils/offline/offlineState", () => ({
	offlineState: {
		isOffline: false,
		getConnectionQuality: () => "good",
		subscribe: (listener) => {
			mocks.listeners.push(listener);
			return () => {};
		},
	},
}));
vi.mock("@/utils/offline/workerClient", () => ({
	offlineWorker: new Proxy(
		{},
		{ get: () => vi.fn(async () => 0) }
	),
}));
vi.mock("@/utils/offline", () => ({
	cacheCustomersFromServer: vi.fn(async () => ({ customers: [] })),
	cachePaymentMethodsFromServer: vi.fn(async () => ({})),
	cacheSalesPersonsFromServer: vi.fn(async () => ({})),
	syncOfflineInvoices: mocks.syncOfflineInvoices,
	syncOfflineExpenses: mocks.syncOfflineExpenses,
	saveOfflineExpense: vi.fn(),
	getPendingExpenses: vi.fn(async () => []),
	getPendingExpenseCount: vi.fn(async () => 0),
	deleteOfflineExpense: vi.fn(),
	discardOfflineExpenseAttachments: vi.fn(),
	cacheExpenseDialogData: vi.fn(),
	cacheInvoiceHistory: vi.fn(),
	cacheUnpaidInvoices: vi.fn(),
	cacheUnpaidSummary: vi.fn(),
}));

globalThis.__ = (text) => text;

const { usePOSSyncStore } = await import("../posSync");

describe("POS sync reconnect", () => {
	beforeEach(() => {
		setActivePinia(createPinia());
		mocks.listeners = [];
		mocks.syncOfflineInvoices.mockClear();
		mocks.syncOfflineExpenses.mockClear();
	});

	it("announces restored connectivity after syncing pending documents", async () => {
		const store = usePOSSyncStore();
		const listener = mocks.listeners.at(-1);
		const received = vi.fn();
		window.addEventListener("posConnectivityRestored", received);

		await listener({ isOffline: true, quality: "none" });
		const reconnect = listener({ isOffline: false, quality: "good" });
		await listener({ isOffline: false, quality: "good" });
		await reconnect;

		expect(mocks.syncOfflineInvoices).toHaveBeenCalledOnce();
		expect(mocks.syncOfflineExpenses).toHaveBeenCalledOnce();
		expect(received).toHaveBeenCalledOnce();
		expect(store.isOffline).toBe(false);

		window.removeEventListener("posConnectivityRestored", received);
	});
});