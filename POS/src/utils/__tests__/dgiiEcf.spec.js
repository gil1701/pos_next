import { describe, expect, it } from "vitest";
import {
	buildPosEcfPayload,
	isDgiiTaxpayerVerified,
	lookupVerifiedDgiiTaxpayer,
	normalizeDgiiTaxId,
	requiresDgiiTaxpayer,
} from "../dgiiEcf";

const buyerIdentityPolicy = {
	required_types: ["31", "44", "45"],
	threshold_type: "32",
	threshold_amount: "250000",
	threshold_currency: "DOP",
};

describe("POS e-CF data", () => {
	it("requires a verified taxpayer for credit fiscal and large consumer receipts", () => {
		expect(requiresDgiiTaxpayer("31", 1, buyerIdentityPolicy)).toBe(true);
		expect(requiresDgiiTaxpayer("44", 1, buyerIdentityPolicy)).toBe(true);
		expect(requiresDgiiTaxpayer("45", 1, buyerIdentityPolicy)).toBe(true);
		expect(requiresDgiiTaxpayer("32", 249999.99, buyerIdentityPolicy)).toBe(false);
		expect(requiresDgiiTaxpayer("32", 250000, buyerIdentityPolicy)).toBe(true);
	});

	it("requires an online taxpayer check when the server policy is missing", () => {
		expect(requiresDgiiTaxpayer("32", 1, null)).toBe(true);
	});

	it("forwards selected special-regime and governmental receipt types", () => {
		for (const ecfType of ["44", "45"]) {
			expect(
				buildPosEcfPayload({
					enabled: true,
					ecfType,
					grandTotal: 100,
					buyerIdentityPolicy,
					taxId: "101-01010-1",
					taxpayer: { found: true, active: true, tax_id: "101010101" },
				})
			).toEqual({ dgii_ecf_type: ecfType, dgii_customer_tax_id: "101010101" });
		}
	});

	it("normalizes and verifies an active DGII registry result against the entered id", () => {
		const taxpayer = { found: true, active: true, tax_id: "101010101" };
		expect(normalizeDgiiTaxId("101-01010-1")).toBe("101010101");
		expect(isDgiiTaxpayerVerified("101-01010-1", taxpayer)).toBe(true);
		expect(isDgiiTaxpayerVerified("101010102", taxpayer)).toBe(false);
		expect(isDgiiTaxpayerVerified("101010101", { ...taxpayer, active: false })).toBe(false);
	});

	it("looks up the taxpayer when payment validation needs verification and preserves leading zeros", async () => {
		const lookedUpTaxIds = [];
		const lookup = async (taxId) => {
			lookedUpTaxIds.push(taxId);
			return { message: { found: true, active: true, tax_id: taxId, legal_name: "Test taxpayer" } };
		};

		const result = await lookupVerifiedDgiiTaxpayer("001-234-56789", lookup);

		expect(lookedUpTaxIds).toEqual(["00123456789"]);
		expect(result.verified).toBe(true);
		expect(result.taxpayer.legal_name).toBe("Test taxpayer");
	});

	it("does not query invalid IDs and rejects inactive or mismatched registry results", async () => {
		let lookupCalled = false;
		const lookup = async () => {
			lookupCalled = true;
		};
		expect(await lookupVerifiedDgiiTaxpayer("123", lookup)).toMatchObject({ verified: false });
		expect(lookupCalled).toBe(false);

		const inactive = await lookupVerifiedDgiiTaxpayer("101010101", async () => ({
			found: true,
			active: false,
			tax_id: "101010101",
		}));
		const mismatched = await lookupVerifiedDgiiTaxpayer("101010101", async () => ({
			found: true,
			active: true,
			tax_id: "101010102",
		}));

		expect(inactive.verified).toBe(false);
		expect(mismatched.verified).toBe(false);
	});

	it("includes the type for every e-CF sale and only forwards verified required ids", () => {
		expect(
			buildPosEcfPayload({
				enabled: true,
				ecfType: "32",
				grandTotal: 100,
				buyerIdentityPolicy,
				taxId: "",
				taxpayer: null,
			})
		).toEqual({ dgii_ecf_type: "32" });
		expect(
			buildPosEcfPayload({
				enabled: true,
				ecfType: "31",
				grandTotal: 100,
				buyerIdentityPolicy,
				taxId: "101-01010-1",
				taxpayer: { found: true, active: true, tax_id: "101010101" },
			})
		).toEqual({ dgii_ecf_type: "31", dgii_customer_tax_id: "101010101" });
		expect(
			buildPosEcfPayload({ enabled: false, ecfType: "31", grandTotal: 100, taxId: "101010101" })
		).toEqual({});
	});
});