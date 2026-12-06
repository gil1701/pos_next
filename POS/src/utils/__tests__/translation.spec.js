/**
 * @vitest-environment node
 */
import { afterEach, describe, expect, it, vi } from "vitest";
import { getPreferredLocale } from "../translation";
import { translatePrintLabel } from "../printLanguage";

describe("POS translation locale resolution", () => {
	afterEach(() => vi.unstubAllGlobals());

	it("prefers the POS locale over the Frappe Desk locale", () => {
		vi.stubGlobal("window", {
			localStorage: { getItem: vi.fn(() => "es") },
			frappe: { boot: { lang: "en" } },
		});

		expect(getPreferredLocale()).toBe("es");
	});

	it("falls back to the Frappe locale when POS has no saved preference", () => {
		vi.stubGlobal("window", {
			localStorage: { getItem: vi.fn(() => null) },
			frappe: { boot: { lang: "es" } },
		});

		expect(getPreferredLocale()).toBe("es");
	});
});

describe("standalone receipt translations", () => {
	afterEach(() => vi.unstubAllGlobals());

	it("prints Spanish labels without waiting for the translation catalog", () => {
		vi.stubGlobal("localStorage", { getItem: vi.fn(() => "es") });

		expect(translatePrintLabel("Invoice #:")).toBe("Factura n.º:");
		expect(translatePrintLabel("Cash")).toBe("Efectivo");
		expect(translatePrintLabel("Thank you for your business!")).toBe(
			"¡Gracias por su preferencia!"
		);
	});

	it("uses the POS translator for non-Spanish receipt labels", () => {
		vi.stubGlobal("localStorage", { getItem: vi.fn(() => "en") });
		vi.stubGlobal("__", vi.fn((source) => `translated:${source}`));

		expect(translatePrintLabel("Invoice #:")).toBe("translated:Invoice #:");
	});
});