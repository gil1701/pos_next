/**
 * @vitest-environment node
 */
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("../printInvoice", () => ({
	silentPrintDoc: vi.fn(),
}));

import { silentPrintDoc } from "../printInvoice";
import { printEODReport, printEODReportInBrowser } from "../printEod";

describe("EOD report printing", () => {
	afterEach(() => {
		vi.unstubAllGlobals();
		vi.clearAllMocks();
	});

	it("keeps QZ Tray as the primary EOD print path", async () => {
		await printEODReport("POS-CLOSING-001");

		expect(silentPrintDoc).toHaveBeenCalledWith(
			"POS Closing Shift",
			"POS-CLOSING-001",
			"POS Next EOD Report"
		);
	});

	it("opens the EOD print view with automatic browser printing enabled", () => {
		const open = vi.fn(() => ({}));
		vi.stubGlobal("window", { open });
		vi.stubGlobal("localStorage", { getItem: vi.fn(() => "es") });

		printEODReportInBrowser("POS-CLOSING-001");

		const [url, target, features] = open.mock.calls[0];
		const params = new URL(url, "http://localhost").searchParams;
		expect(url).toContain("/printview?");
		expect(target).toBe("_blank");
		expect(features).toContain("width=800");
		expect(params.get("doctype")).toBe("POS Closing Shift");
		expect(params.get("name")).toBe("POS-CLOSING-001");
		expect(params.get("format")).toBe("POS Next EOD Report");
		expect(params.get("_lang")).toBe("es");
		expect(params.get("trigger_print")).toBe("1");
	});

	it("reports when the browser blocks the print window", () => {
		vi.stubGlobal("window", { open: vi.fn(() => null) });

		expect(() => printEODReportInBrowser("POS-CLOSING-001")).toThrow(/popup/i);
	});
});