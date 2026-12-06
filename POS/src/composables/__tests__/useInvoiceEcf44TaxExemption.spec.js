import { createPinia, setActivePinia } from "pinia";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("frappe-ui", () => ({
	createResource: () => ({ submit: vi.fn(), fetch: vi.fn(), reload: vi.fn(), data: null }),
	call: vi.fn(),
}));
vi.mock("@/utils/offline", () => ({
	isOffline: () => true,
	getCachedItem: vi.fn(),
}));
vi.mock("@/stores/serialNumber", () => ({
	useSerialNumberStore: () => ({ returnSerials: vi.fn() }),
}));

const { useInvoice } = await import("../useInvoice");

function makeInvoice({ taxInclusive = false, price = 100 } = {}) {
	const invoice = useInvoice();
	invoice.taxRules.value = [{ charge_type: "On Net Total", rate: 18 }];
	invoice.taxInclusive.value = taxInclusive;
	invoice.addItem(
		{
			item_code: "A",
			rate: price,
			price_list_rate: price,
			uom: "Nos",
			stock_uom: "Nos",
			conversion_factor: 1,
		},
		1
	);
	return invoice;
}

describe("e-CF 44 tax exemption in the POS cart", () => {
	beforeEach(() => setActivePinia(createPinia()));

	it("keeps the item price when ITBIS is set to zero, then restores normal tax", () => {
		const invoice = makeInvoice();
		expect(invoice.totalTax.value).toBe(18);
		expect(invoice.grandTotal.value).toBe(118);

		invoice.setEcf44TaxAdjustment("zero");
		expect(invoice.totalTax.value).toBe(0);
		expect(invoice.invoiceItems.value[0].amount).toBe(100);
		expect(invoice.grandTotal.value).toBe(100);

		invoice.setEcf44TaxAdjustment(null);
		expect(invoice.totalTax.value).toBe(18);
		expect(invoice.grandTotal.value).toBe(118);
	});

	it("deducts included ITBIS from the amount due when automatic adjustment is selected", () => {
		const invoice = makeInvoice({ taxInclusive: true, price: 118 });
		expect(invoice.invoiceItems.value[0].amount).toBe(100);
		expect(invoice.totalTax.value).toBe(18);

		invoice.setEcf44TaxAdjustment("auto");
		expect(invoice.invoiceItems.value[0].amount).toBe(100);
		expect(invoice.totalTax.value).toBe(0);
		expect(invoice.grandTotal.value).toBe(100);
		expect(invoice.formatItemsForSubmission(invoice.invoiceItems.value)[0].rate).toBe(100);
	});

	it("keeps the tax-inclusive price when setting ITBIS to zero", () => {
		const invoice = makeInvoice({ taxInclusive: true, price: 118 });

		invoice.setEcf44TaxAdjustment("zero");
		expect(invoice.invoiceItems.value[0].amount).toBe(118);
		expect(invoice.totalTax.value).toBe(0);
		expect(invoice.grandTotal.value).toBe(118);
	});
});