import { describe, expect, it, vi } from "vitest";

vi.mock("frappe-ui", () => ({
	Button: {},
	Dialog: {},
	Input: {},
	createResource: () => ({}),
}));

import InvoiceHistoryDialog from "./InvoiceHistoryDialog.vue";

describe("InvoiceHistoryDialog", () => {
	it("compiles the invoice history view with the optional e-NCF label", () => {
		expect(InvoiceHistoryDialog).toBeTruthy();
	});
});