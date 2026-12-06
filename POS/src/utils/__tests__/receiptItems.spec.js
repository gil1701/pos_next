import { describe, expect, it } from "vitest";
import { buildReceiptItemCodeMarkup } from "../receiptItems";

describe("receipt item code", () => {
	it("renders the product code as escaped secondary text", () => {
		expect(buildReceiptItemCodeMarkup("SKU-001")).toBe(
			'<div class="item-code">SKU-001</div>'
		);
		expect(buildReceiptItemCodeMarkup("SKU <001> &")).toContain("SKU &lt;001&gt; &amp;");
	});

	it("omits an empty product code", () => {
		expect(buildReceiptItemCodeMarkup("")).toBe("");
		expect(buildReceiptItemCodeMarkup(null)).toBe("");
	});
});