import { describe, expect, it } from "vitest";
import { normalizeDgiiEncfStatus } from "../dgiiEcfStatus";

describe("normalizeDgiiEncfStatus", () => {
	it("keeps the direct status payload returned by frappe-ui call", () => {
		const status = {
			installed: true,
			global_enabled: true,
			enabled: true,
			company: "IMPLEMENTACION ENCF",
			message: "dgii_encf is installed and electronic invoicing is enabled for this company.",
		};

		expect(normalizeDgiiEncfStatus(status)).toBe(status);
	});

	it("unwraps a response envelope when its message contains the status object", () => {
		const status = { installed: true, global_enabled: true, enabled: true };

		expect(normalizeDgiiEncfStatus({ message: status })).toBe(status);
	});

	it("returns an empty status for malformed responses", () => {
		expect(normalizeDgiiEncfStatus(null)).toEqual({});
		expect(normalizeDgiiEncfStatus({ message: "not a status" })).toEqual({});
	});
});