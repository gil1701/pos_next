/**
 * @vitest-environment node
 */
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { translatePrintLabel } from "../printLanguage";

vi.mock("frappe-ui", () => ({ createResource: vi.fn() }));

let getPreferredLocale;

beforeAll(async () => {
	vi.stubGlobal("localStorage", {
		getItem: vi.fn(() => null),
		setItem: vi.fn(),
		removeItem: vi.fn(),
	});
	({ getPreferredLocale } = await import("../translation"));
});

describe("POS translation locale resolution", () => {
	afterEach(() => vi.unstubAllGlobals());

	it("prefers the POS locale over the Frappe Desk locale", () => {
		vi.stubGlobal("window", {
			localStorage: { getItem: vi.fn(() => "es") },
			frappe: { boot: { lang: "en" } },
		});

		expect(getPreferredLocale()).toBe("es");
	});

	it("normalizes regional Spanish locale codes", () => {
		vi.stubGlobal("window", {
			localStorage: { getItem: vi.fn(() => null) },
			frappe: { boot: { lang: "es-DO" } },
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