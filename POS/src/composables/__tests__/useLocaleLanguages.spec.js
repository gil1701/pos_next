import { describe, expect, it } from "vitest"
import { SUPPORTED_LOCALES } from "../../utils/locales"

describe("POS language switcher locales", () => {
	it("exposes only English and Spanish", () => {
		expect(Object.keys(SUPPORTED_LOCALES).sort()).toEqual(["en", "es"])
		expect(SUPPORTED_LOCALES.es).toMatchObject({
			name: "Spanish",
			nativeName: "Español",
			countryCode: "do",
			dir: "ltr",
		})
		expect(SUPPORTED_LOCALES.en).toMatchObject({
			name: "English",
			nativeName: "English",
		})
	})
})
