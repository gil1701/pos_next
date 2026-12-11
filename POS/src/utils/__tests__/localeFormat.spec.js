import { afterAll, afterEach, describe, expect, it, vi } from "vitest";
import {
	DEFAULT_LOCALE,
	formatCurrency,
	formatCurrencyNumber,
	formatDate,
	formatDateTime,
	formatNumber,
	formatTime,
	getSystemLocale,
	getCurrencySymbol,
	setLocale,
} from "../currency";
import { useFormatters } from "../../composables/useFormatters";

const NO_ARABIC_DIGITS = /^[^\u0660-\u0669\u06F0-\u06F9]*$/;

describe("locale formatting", () => {
	afterAll(() => setLocale("en"));
	afterEach(() => vi.unstubAllGlobals());

	it("follows the user's language and keeps en-US as the fallback", () => {
		setLocale(null);
		expect(DEFAULT_LOCALE).toBe("en-US");
		setLocale("ar");
		expect(DEFAULT_LOCALE).toBe("ar-EG-u-nu-latn");
		setLocale("es");
		expect(DEFAULT_LOCALE).toBe("es-DO-u-nu-latn");
		setLocale("pt-br");
		expect(DEFAULT_LOCALE).toBe("pt-BR-u-nu-latn");
	});

	it("formats numbers with the system locale independently of the POS language", () => {
		vi.stubGlobal("navigator", { languages: ["en-US"], language: "en-US" });
		setLocale("es");
		expect(getSystemLocale()).toBe("en-US");
		expect(formatCurrencyNumber(999.99)).toBe("999.99");
		expect(formatCurrencyNumber(1000)).toBe("1,000.00");
		expect(formatCurrencyNumber(1234567.89)).toBe("1,234,567.89");
		expect(formatCurrency(1000, "USD")).toBe("$ 1,000.00");
		expect(useFormatters().formatCurrency(1234.5)).toBe("1,234.50");
		expect(useFormatters().formatQuantity(1234.5)).toBe("1,234.5");
		expect(useFormatters().formatPercentage(1234.5)).toBe("1,234.5%");
		expect(formatNumber(1234567.89)).toBe("1,234,567.89");

		vi.stubGlobal("navigator", { languages: ["de-DE"], language: "de-DE" });
		expect(formatCurrencyNumber(1234567.89)).toBe("1.234.567,89");
		expect(useFormatters().formatQuantity(1234.5)).toBe("1.234,5");
	});

	it("formats Arabic dates with month names and Latin digits", () => {
		setLocale("ar");
		expect(formatDate("2026-11-05")).toBe("5 نوفمبر 2026");
		expect(formatTime("2026-11-05 21:15:00")).toBe("9:15 م");
		expect(formatTime("09:05:33.123")).toBe("9:05 ص");
		expect(formatDateTime("2026-11-05 21:15:00")).toBe("5 نوفمبر 2026، 9:15 م");
		expect(formatDateTime("2026-11-05 21:15:00")).toMatch(NO_ARABIC_DIGITS);
	});

	it("formats English dates unambiguously", () => {
		setLocale("en");
		expect(formatDate("2026-11-05")).toBe("Nov 5, 2026");
		expect(formatTime("21:15")).toBe("9:15 PM");
		expect(formatDateTime(new Date(2026, 10, 5, 21, 15))).toBe("Nov 5, 2026, 9:15 PM");
		expect(formatDate("")).toBe("");
		expect(formatDate("not a date")).toBe("");
	});

	it("shows ج.م after the amount in Arabic and E£ before it otherwise", () => {
		setLocale("ar");
		expect(getCurrencySymbol("EGP")).toBe("ج.م");
		expect(formatCurrency(1234.5, "EGP", "ar-EG-u-nu-latn")).toBe("1,234.50 ج.م");
		expect(formatCurrency(-5, "EGP", "ar-EG-u-nu-latn")).toBe("\u2066-5.00\u2069 ج.م");
		expect(formatCurrencyNumber(1234.5, "ar-EG-u-nu-latn")).toBe("1,234.50");
		expect(formatCurrency(1234.5, "EGP", "ar-EG-u-nu-latn")).toMatch(NO_ARABIC_DIGITS);
		setLocale("en");
		expect(getCurrencySymbol("EGP")).toBe("E£");
		expect(formatCurrency(1234.5, "EGP", "en-US")).toBe("E£ 1,234.50");
		expect(formatCurrency(-5, "EGP", "en-US")).toBe("-E£ 5.00");
	});

	it("routes useFormatters dates through the same helpers", () => {
		setLocale("ar");
		const f = useFormatters();
		expect(f.formatDate("2026-11-05")).toBe("5 نوفمبر 2026");
		expect(f.formatTime("15:31:22.975239")).toBe("3:31 م");
		expect(f.formatDateTime("2026-11-05 21:15:00")).toBe("5 نوفمبر 2026، 9:15 م");
	});
});
