function escapeHtml(value) {
	return String(value ?? "").replace(/[&<>"']/g, (character) => {
		const entities = {
			"&": "&amp;",
			"<": "&lt;",
			">": "&gt;",
			'"': "&quot;",
			"'": "&#39;",
		};
		return entities[character];
	});
}

function getTaxLabel(tax, translate) {
	const label = tax?.description || tax?.account_head || translate("Tax");
	const rate = Number.parseFloat(tax?.rate);
	const suffix =
		Number.isFinite(rate) && rate !== 0 && tax?.charge_type !== "Actual" && !String(label).includes("%")
			? ` @ (${rate}%)`
			: "";
	return `${label}${suffix}`;
}

function parseTaxDetails(value) {
	if (value && typeof value === "object") return value;
	if (typeof value !== "string" || !value.trim()) return null;
	try {
		const parsed = JSON.parse(value);
		return parsed && typeof parsed === "object" ? parsed : null;
	} catch {
		return null;
	}
}

function getTaxAmount(detail) {
	if (Array.isArray(detail)) return Number.parseFloat(detail[1]) || 0;
	if (detail && typeof detail === "object") {
		return Number.parseFloat(detail.tax_amount ?? detail.amount ?? detail.value) || 0;
	}
	return Number.parseFloat(detail) || 0;
}

function getItemTaxBase(item) {
	const amount = Number.parseFloat(item?.amount);
	if (Number.isFinite(amount) && amount !== 0) return Math.abs(amount);
	const quantity = Number.parseFloat(item?.qty ?? item?.quantity) || 0;
	const rate = Number.parseFloat(item?.rate ?? item?.price_list_rate) || 0;
	return Math.abs(quantity * rate);
}

function allocateTaxAmount(amounts, indexes, amount, weightForIndex) {
	if (!indexes.length) return;
	const totalWeight = indexes.reduce((sum, index) => sum + weightForIndex(index), 0);
	let allocated = 0;
	indexes.forEach((index, position) => {
		const share =
			position === indexes.length - 1
				? amount - allocated
				: totalWeight > 0
					? Math.round((amount * weightForIndex(index) * 100) / totalWeight) / 100
					: amount / indexes.length;
		amounts[index] += share;
		allocated += share;
	});
}

/** Return the ERPNext-calculated tax total for each invoice item row. */
export function getReceiptItemTaxAmounts(invoiceData) {
	const items = Array.isArray(invoiceData?.items) ? invoiceData.items : [];
	const taxes = Array.isArray(invoiceData?.taxes) ? invoiceData.taxes : [];
	const amounts = items.map(() => 0);

	taxes.forEach((tax) => {
		const details = parseTaxDetails(tax?.item_wise_tax_detail);
		if (details) {
			const assignedRows = new Set();
			Object.entries(details).forEach(([key, detail]) => {
				const detailAmount = getTaxAmount(detail);
				const rowIndex = items.findIndex((item) => String(item?.name || "") === key);
				if (rowIndex >= 0) {
					amounts[rowIndex] += detailAmount;
					assignedRows.add(rowIndex);
					return;
				}

				const matchingIndexes = items
					.map((item, index) => (String(item?.item_code || "") === key ? index : -1))
					.filter((index) => index >= 0 && !assignedRows.has(index));
				allocateTaxAmount(amounts, matchingIndexes, detailAmount, (index) =>
					getItemTaxBase(items[index])
				);
				matchingIndexes.forEach((index) => assignedRows.add(index));
			});
			if (assignedRows.size) return;
		}

		const accountHead = String(tax?.account_head || "").toLocaleLowerCase();
		if (!accountHead) return;
		const matchingRates = items.map((item) => {
			const rates = parseTaxDetails(item?.item_tax_rate);
			const match = Object.entries(rates || {}).find(
				([account]) => String(account).toLocaleLowerCase() === accountHead
			);
			return match ? Number.parseFloat(match[1]) || 0 : 0;
		});
		const eligibleIndexes = matchingRates
			.map((rate, index) => (rate ? index : -1))
			.filter((index) => index >= 0);
		const rowAmount = Number.parseFloat(tax?.tax_amount_after_discount_amount);
		const taxAmount = Number.isFinite(rowAmount) && rowAmount !== 0
			? rowAmount
			: Number.parseFloat(tax?.tax_amount) || 0;
		allocateTaxAmount(amounts, eligibleIndexes, taxAmount, (index) =>
			getItemTaxBase(items[index]) * Math.abs(matchingRates[index])
		);
	});

	return amounts;
}

/** Build the receipt's grouped tax lines and three-column subtotal. */
export function buildReceiptTaxBreakdown(invoiceData, translate, formatCurrency) {
	const positiveCreditNote = invoiceData?.is_return && String(invoiceData?.dgii_ecf_type) === "34";
	const taxes = Array.isArray(invoiceData?.taxes) ? invoiceData.taxes : [];
	const itemTaxes = getReceiptItemTaxAmounts(invoiceData);
	const itemTaxTotal = itemTaxes.reduce((sum, amount) => sum + amount, 0);
	const reportedTotal = Number.parseFloat(
		invoiceData?.total_taxes_and_charges ?? invoiceData?.total_tax
	);
	const rowsTotal = taxes.reduce((sum, tax) => sum + (Number.parseFloat(tax?.tax_amount) || 0), 0);
	const totalTaxes = Number.isFinite(reportedTotal) && reportedTotal !== 0 ? reportedTotal : rowsTotal;
	if (!totalTaxes && !taxes.some((tax) => Number.parseFloat(tax?.tax_amount))) return "";

	const rowsWithAmounts = taxes.filter((tax) => Number.parseFloat(tax?.tax_amount));
	const groupedTaxes = new Map();
	rowsWithAmounts.forEach((tax) => {
		const label = tax?.description || tax?.account_head || translate("Tax");
		const rate = Number.parseFloat(tax?.rate);
		const hasRate = Number.isFinite(rate) && rate !== 0 && tax?.charge_type !== "Actual";
		const groupKey = `${String(label).trim().toLocaleLowerCase()}|${hasRate ? rate : ""}`;
		const group = groupedTaxes.get(groupKey) || { label: getTaxLabel(tax, translate), amount: 0 };
		group.amount += Number.parseFloat(tax.tax_amount) || 0;
		groupedTaxes.set(groupKey, group);
	});
	const taxLines = [...groupedTaxes.values()]
		.filter((group) => group.amount)
		.map(
			(group) =>
				`<div class="total-row"><span>${escapeHtml(group.label)}:</span><span>${formatCurrency(
					positiveCreditNote ? Math.abs(group.amount) : group.amount
				)}</span></div>`
		)
		.join("");

	const subtotal = (Number.parseFloat(invoiceData?.grand_total) || 0) - totalTaxes;
	return `<div class="total-row subtotal-row"><span>${translate("Subtotal:")}</span><span>${formatCurrency(
		positiveCreditNote ? Math.abs(itemTaxTotal) : itemTaxTotal
	)}</span><span>${formatCurrency(positiveCreditNote ? Math.abs(subtotal) : subtotal)}</span></div>${taxLines}<div class="total-row total-tax-row"><span>${translate(
		"Total taxes:"
	)}</span><span>${formatCurrency(positiveCreditNote ? Math.abs(totalTaxes) : totalTaxes)}</span></div>`;
}