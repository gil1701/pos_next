import { describe, expect, it } from "vitest";
import { clonePosSettings, getChangedPosSettings } from "../posSettingsDiff";

describe("POS settings updates", () => {
	it("sends only changed values, not stale metadata or untouched settings", () => {
		const original = {
			modified: "old timestamp",
			allow_credit_sale: 0,
			use_exact_amount: 1,
		};
		const current = { ...original, allow_credit_sale: 1 };

		expect(getChangedPosSettings(current, original)).toEqual({ allow_credit_sale: 1 });
	});

	it("detects changes within child table settings", () => {
		const original = { allowed_locales: [{ language: "es" }] };
		const current = { allowed_locales: [{ language: "es" }, { language: "en" }] };

		expect(getChangedPosSettings(current, original)).toEqual(current);
	});

	it("returns an independent snapshot of loaded settings", () => {
		const loaded = { allow_credit_sale: 0, allowed_locales: [{ language: "es" }] };
		const snapshot = clonePosSettings(loaded);

		snapshot.allowed_locales[0].language = "en";
		expect(loaded.allowed_locales[0].language).toBe("es");
	});
});