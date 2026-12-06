/**
 * @vitest-environment jsdom
 */
import { createPinia, setActivePinia } from "pinia";
import { nextTick } from "vue";
import { beforeEach, describe, expect, it, vi } from "vitest";

const { apiCall } = vi.hoisted(() => ({ apiCall: vi.fn() }));

vi.mock("frappe-ui", () => ({
	call: apiCall,
	createResource: () => ({ submit: vi.fn(), fetch: vi.fn(), reload: vi.fn() }),
}));
vi.mock("@/utils/qzTray", async () => {
	const { ref } = await import("vue");
	return {
		qzConnected: ref(false),
		qzConnecting: ref(false),
		qzCertStatus: ref("unknown"),
		connect: vi.fn(),
		findPrinters: vi.fn(),
		getSavedPrinterName: vi.fn(() => ""),
		savePrinterName: vi.fn(),
	};
});
vi.mock("@/composables/useToast", () => ({
	useToast: () => ({ showSuccess: vi.fn(), showError: vi.fn() }),
}));

const { useQzTray } = await import("../useQzTray");
const { usePOSSettingsStore } = await import("@/stores/posSettings");

describe("useQzTray certificate check", () => {
	beforeEach(() => {
		localStorage.removeItem("pos_qz_cert_ready");
		apiCall.mockReset();
		apiCall.mockResolvedValue({ message: "certificate" });
		setActivePinia(createPinia());
	});

	it("checks for a certificate only after silent printing is enabled", async () => {
		const settings = usePOSSettingsStore();
		settings.settings.silent_print = 0;
		settings.isLoaded = true;

		useQzTray();
		expect(apiCall).not.toHaveBeenCalled();

		settings.settings.silent_print = 1;
		await nextTick();

		expect(apiCall).toHaveBeenCalledTimes(1);
		expect(apiCall).toHaveBeenCalledWith("pos_next.api.qz.get_certificate");
	});
});