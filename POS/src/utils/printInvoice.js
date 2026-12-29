import { call } from "@/utils/apiWrapper";
import { formatCurrencyNumber, formatDate, formatDateTime, formatNumber } from "@/utils/currency";
import { logger } from "@/utils/logger";
import { getOfflineReceiptPayload } from "@/utils/offline/offlineReceiptCache";
import { getOfflineInvoiceByOfflineId } from "@/utils/offline/sync";
import { offlineWorker } from "@/utils/offline/workerClient";
import { printHTML as qzPrintHTML } from "@/utils/qzTray";
import { usePOSSettingsStore } from "@/stores/posSettings";
import { buildReceiptItemCodeMarkup } from "@/utils/receiptItems";
import { buildReceiptTaxBreakdown, getReceiptItemTaxAmounts } from "@/utils/receiptTaxes";
import {
	buildDgiiIssuerSection,
	buildDgiiReceiptQr,
	buildDgiiReceiptSection,
} from "@/utils/dgiiEcfReceipt";
import { getPrintLanguage, translatePrintLabel } from "@/utils/printLanguage";

const log = logger.create("PrintInvoice");

const DEFAULT_PRINT_FORMAT = "POS Next Receipt";

// ============================================================================
// Shared helpers
// ============================================================================

function formatCurrency(amount) {
	return formatCurrencyNumber(Number.parseFloat(amount || 0));
}

export function getInvoicePrintFilename(invoiceData) {
	const sanitize = (value) =>
		String(value || "")
			.replace(/[^A-Za-z0-9._-]+/g, "-")
			.replace(/^[ ._-]+|[ ._-]+$/g, "");

	return (
		sanitize(
			invoiceData?.dgii_encf || invoiceData?.dgii_generated_encf || invoiceData?.encf
		) || sanitize(invoiceData?.name) || "invoice"
	);
}

async function resolveInvoicePrintFilename(invoiceData) {
	const localFilename = getInvoicePrintFilename(invoiceData);
	if (
		invoiceData?.dgii_encf ||
		invoiceData?.dgii_generated_encf ||
		invoiceData?.encf ||
		isLocalOnlyInvoiceName(invoiceData?.name)
	) {
		return localFilename;
	}

	try {
		const result = await call("pos_next.api.dgii.get_pos_invoice_ecf_number", {
			invoice_name: invoiceData.name,
		});
		const response =
			result && typeof result === "object" && Object.prototype.hasOwnProperty.call(result, "message")
				? result.message
				: result;
		const number =
			response && typeof response === "object"
				? response.dgii_encf || response.encf
				: response;
		return getInvoicePrintFilename({ name: invoiceData.name, dgii_encf: number });
	} catch (error) {
		log.debug("Could not load the invoice e-CF number for its print filename:", error);
		return localFilename;
	}
}

function formatPrintPercentage(value, decimals) {
	return formatNumber(Number(value), {
		minimumFractionDigits: decimals,
		maximumFractionDigits: decimals,
	});
}

/** POS Settings flag (default OFF): print sales persons when an invoice has several. */
function shouldPrintMultipleSalesPersons() {
	try {
		return Boolean(usePOSSettingsStore().settings?.print_multiple_sales_persons);
	} catch (err) {
		log.warn("Could not read print_multiple_sales_persons setting:", err);
		return false;
	}
}

function getSalesPersonNames(invoiceData) {
	const salesTeam = invoiceData.sales_team;
	if (!Array.isArray(salesTeam) || salesTeam.length === 0) return "";
	if (salesTeam.length > 1 && !shouldPrintMultipleSalesPersons()) return "";
	return salesTeam
		.map((row) => row.sales_person_name || row.sales_person)
		.filter(Boolean)
		.join(", ");
}

/**
 * Fall back to summing payment rows when paid_amount is not set —
 * offline invoices lack paid_amount until server submission.
 */
function derivePaidAmount(invoiceData) {
	if (invoiceData.paid_amount != null) return invoiceData.paid_amount;
	if (!Array.isArray(invoiceData.payments)) return 0;
	return invoiceData.payments.reduce((sum, p) => sum + (Number.parseFloat(p.amount) || 0), 0);
}

function isPartiallyPaid(invoiceData, paidAmount) {
	const grandTotal = Math.abs(Number.parseFloat(invoiceData.grand_total) || 0);
	if (invoiceData.outstanding_amount != null) {
		const outstandingAmount = Number.parseFloat(invoiceData.outstanding_amount) || 0;
		return outstandingAmount > 0 && outstandingAmount < grandTotal;
	}

	const paid = Math.abs(Number.parseFloat(paidAmount) || 0);
	if (paid > 0) return paid < grandTotal;
	return invoiceData.status === "Partly Paid";
}

/** Sales Invoices not yet on the server (offline queue / local receipt id). */
export function isLocalOnlyInvoiceName(name) {
	return (
		typeof name === "string" &&
		(name.startsWith("OFFLINE-") || name.startsWith("pos_offline_"))
	);
}

/**
 * Fire-and-forget: flag the queued invoice as printed so a later edit
 * can warn the cashier a physical receipt is already in the customer's hands.
 * Silently no-ops for synced / server-side invoices.
 */
function flagOfflineInvoicePrinted(invoiceName) {
	if (!isLocalOnlyInvoiceName(invoiceName)) return;
	// Don't await — printing should never block on this bookkeeping call.
	offlineWorker.markOfflineInvoicePrinted(invoiceName).catch((err) => {
		log.warn("Failed to mark offline invoice printed:", err?.message || err);
	});
}

/**
 * Build a minimal printable receipt doc from a raw queued invoice payload
 * (the dict stored in IndexedDB invoice_queue.data). Used when sessionStorage
 * has been wiped but the invoice is still in the local queue.
 */
function receiptDocFromQueuedInvoice(offlineId, raw) {
	const items = Array.isArray(raw.items) ? raw.items : [];
	const payments = Array.isArray(raw.payments) ? raw.payments : [];
	const grandTotal = Number.parseFloat(raw.grand_total) || 0;
	const paidAmount = payments.reduce((sum, p) => sum + (Number.parseFloat(p.amount) || 0), 0);
	return {
		name: offlineId,
		doctype: "Sales Invoice",
		is_offline: true,
		pos_profile: raw.pos_profile,
		posting_date: raw.posting_date || new Date().toISOString().slice(0, 10),
		company: raw.company,
		customer_name: raw.customer,
		sales_team: raw.sales_team,
		coupon_code: raw.coupon_code,
		items: items.map((item) => ({
			...item,
			quantity: item.quantity ?? item.qty,
		})),
		grand_total: grandTotal,
		total_taxes_and_charges: Number.parseFloat(raw.total_tax) || 0,
		discount_amount: Number.parseFloat(raw.total_discount) || 0,
		payments,
		paid_amount: paidAmount,
		change_amount: Number.parseFloat(raw.change_amount) || 0,
		outstanding_amount: Math.max(0, grandTotal - paidAmount),
		status: grandTotal - paidAmount < 0.01 ? "Paid" : "Unpaid",
		docstatus: 0,
	};
}

/**
 * Hydrate a local-only invoice from cache. Checks sessionStorage first
 * (fast path, survives within the tab), then falls back to IndexedDB
 * (survives page reloads while the invoice is still in the offline queue).
 * Prevents server print / get_invoice for synthetic pos_offline_* ids.
 */
export async function hydrateLocalOnlyInvoice(invoiceData) {
	if (!invoiceData?.name || !isLocalOnlyInvoiceName(invoiceData.name)) return invoiceData;
	if (invoiceData.items?.length > 0) return invoiceData;

	const cached = getOfflineReceiptPayload(invoiceData.name);
	if (cached?.items?.length > 0) return cached;

	// sessionStorage wiped (page reload) — rebuild from IndexedDB queue.
	try {
		const queued = await getOfflineInvoiceByOfflineId(invoiceData.name);
		if (queued?.items?.length > 0) {
			return receiptDocFromQueuedInvoice(invoiceData.name, queued);
		}
	} catch (err) {
		log.warn("IndexedDB hydrate fallback failed:", err?.message || err);
	}

	return invoiceData;
}

const RECEIPT_STYLES = `
	* { margin: 0; padding: 0; box-sizing: border-box; }
	body {
		font-family: 'Courier New', monospace;
		padding: 10px; width: 80mm; margin: 0; max-width: 80mm;
		font-weight: bold; color: black;
	}
	.receipt { width: 100%; }
	.header { text-align: center; margin-bottom: 20px; border-bottom: 2px dashed #000; padding-bottom: 10px; }
	.company-name { font-size: 18px; font-weight: bold; margin-bottom: 5px; }
	.invoice-info { margin-bottom: 15px; font-size: 12px; }
	.invoice-info div { display: flex; justify-content: space-between; margin-bottom: 3px; }
	.partial-status { color: #000; font-weight: bold; margin-bottom: 5px; }
	.items-table { width: 100%; margin-bottom: 15px; border-top: 1px dashed #000; border-bottom: 1px dashed #000; padding: 10px 0; }
	.item-row { margin-bottom: 10px; font-size: 12px; }
	.item-name { font-weight: bold; margin-bottom: 3px; }
	.item-code { font-size: 9px; font-weight: normal; text-align: left; margin-top: 1px; word-break: break-word; }
	.item-details { display: grid; grid-template-columns: minmax(0, 1fr) max-content max-content; column-gap: 12px; align-items: baseline; font-size: 11px; }
	.item-tax { text-align: right; white-space: nowrap; }
	.item-details > :last-child { text-align: right; white-space: nowrap; }
	.subtotal-row { display: grid; grid-template-columns: minmax(0, 1fr) max-content max-content; column-gap: 12px; }
	.subtotal-row > :nth-child(2),
	.subtotal-row > :last-child { text-align: right; white-space: nowrap; }
	.total-tax-row { border-top: 2px solid #000; padding-top: 4px; }
	.item-discount { display: flex; justify-content: space-between; font-size: 10px; margin-top: 2px; }
	.item-serials { font-size: 9px; margin-top: 3px; padding: 3px 5px; border: 1px dashed #000; border-radius: 2px; }
	.item-serials-label { font-weight: bold; margin-bottom: 2px; }
	.item-serials-list { word-break: break-all; }
	.totals { margin-top: 15px; border-top: 1px dashed #000; padding-top: 10px; }
	.total-row { display: flex; justify-content: space-between; margin-bottom: 5px; font-size: 12px; }
	.grand-total { font-size: 16px; font-weight: bold; border-top: 2px solid #000; padding-top: 10px; margin-top: 10px; }
	.payments { margin-top: 15px; border-top: 1px dashed #000; padding-top: 10px; }
	.payment-row { display: flex; justify-content: space-between; margin-bottom: 3px; font-size: 11px; }
	.total-paid { font-weight: bold; border-top: 1px solid #000; padding-top: 5px; margin-top: 5px; }
	.outstanding-row {
		display: flex; justify-content: space-between; font-size: 13px; font-weight: bold;
		border: 1px solid #000; padding: 8px; margin-top: 8px; border-radius: 4px;
	}
	.offline-badge {
		text-align: center; font-size: 11px; font-weight: bold;
		border: 1px dashed #000; padding: 4px; margin-bottom: 10px;
	}
	.footer { text-align: center; margin-top: 20px; padding-top: 10px; border-top: 2px dashed #000; font-size: 11px; }
	@media print {
		@page { size: 80mm auto; margin: 0; }
		body { width: 80mm; padding: 5mm; margin: 0; }
		.no-print { display: none; }
	}
`;

/**
 * Inner receipt HTML (no shell). Used for local/offline invoices and QZ Tray.
 */
export function buildReceiptHTML(invoiceData) {
	const t = translatePrintLabel;
	const positiveCreditNote = invoiceData.is_return && String(invoiceData.dgii_ecf_type) === "34";
	const items = invoiceData.items || [];
	const paidAmount = derivePaidAmount(invoiceData);
	const salesPersonNames = getSalesPersonNames(invoiceData);
	const itemTaxAmounts = getReceiptItemTaxAmounts(invoiceData);
	const dgiiIssuerSection = buildDgiiIssuerSection(invoiceData);
	const dgiiReceiptSection = buildDgiiReceiptSection(invoiceData, t);
	const dgiiReceiptQr = buildDgiiReceiptQr(invoiceData);
	const taxBreakdown = buildReceiptTaxBreakdown(invoiceData, t, formatCurrency);
	const itemsHtml = items
		.map((item, itemIndex) => {
			const discountAmount = Number.parseFloat(item.discount_amount) || 0;
			const qty = item.quantity || item.qty || 0;
			const discountTotal = Math.abs(discountAmount) * Math.abs(Number.parseFloat(qty) || 0);
			const displayDiscountTotal = formatCurrency(discountTotal);
			const hasDiscount =
				(item.discount_percentage && Number.parseFloat(item.discount_percentage) > 0) ||
				(positiveCreditNote ? Math.abs(discountAmount) > 0 : discountAmount > 0);
			const isFree = item.is_free_item;
			// PN-130: name the Friends & Family discount on the receipt.
			const isFnf =
				item.discount_source === "friends_and_family" ||
				item.posnext_discount_source === "friends_and_family";
			const discountLabel = isFnf ? t("Friends & Family discount") : t("Discount");
			const displayQty = positiveCreditNote ? Math.abs(Number.parseFloat(qty) || 0) : qty;
			const displayRate =
				hasDiscount && item.price_list_rate != null
					? item.price_list_rate
					: (item.rate ?? item.price_list_rate ?? 0);
			const subtotal = qty * displayRate;
			return `
						<div class="item-row">
							<div class="item-name">${item.item_name || item.item_code} ${isFree ? t("(FREE)") : ""}</div>
							${buildReceiptItemCodeMarkup(item.item_code)}
							<div class="item-details">
								<span>${displayQty} × ${formatCurrency(
									positiveCreditNote ? Math.abs(Number.parseFloat(displayRate) || 0) : displayRate
								)}</span>
								<span class="item-tax">${formatCurrency(itemTaxAmounts[itemIndex] || 0)}</span>
								<span><strong>${formatCurrency(
									positiveCreditNote ? Math.abs(subtotal) : subtotal
								)}</strong></span>
							</div>
							${
								hasDiscount
									? `<div class="item-discount"><span>${discountLabel} ${
											item.discount_percentage
												? `(${formatPrintPercentage(item.discount_percentage, 2)}%)`
												: ""
										}:</span><span>${positiveCreditNote ? "" : "-"}${displayDiscountTotal}</span></div>`
									: ""
							}
							${
								item.serial_no
									? `<div class="item-serials"><div class="item-serials-label">${t(
 										"Serial No:"
 								  )}</div><div class="item-serials-list">${String(
											item.serial_no
									  ).replace(/\n/g, ", ")}</div></div>`
									: ""
							}
						</div>`;
		})
		.join("");

	return `
			<div class="receipt">
				<div class="header">
					<div class="company-name">${invoiceData.company || "POS Next"}</div>
					${dgiiIssuerSection}
					<div style="font-size: 12px;">${t(invoiceData.header || "TAX INVOICE")}</div>
				</div>

				${invoiceData.is_offline ? `<div class="offline-badge">${t("OFFLINE — PENDING SYNC")}</div>` : ""}

				<div class="invoice-info">
					<div><span>${t("Invoice #:")}</span><span><strong>${invoiceData.name}</strong></span></div>
					<div><span>${t("Date:")}</span><span>${
		invoiceData.posting_date && !invoiceData.posting_time
			? formatDate(invoiceData.posting_date)
			: formatDateTime(
					invoiceData.posting_date
						? `${invoiceData.posting_date} ${invoiceData.posting_time}`
						: Date.now()
			  )
	}</span></div>
					${
						dgiiReceiptSection ||
						(invoiceData.customer_name || invoiceData.customer
							? `<div><span>${t("Customer:")}</span><span>${
									invoiceData.customer_name || invoiceData.customer
							  }</span></div>`
							: "")
					}
					${
						salesPersonNames
							? `<div><span>${t(
									"Sales Person"
							  )}:</span><span>${salesPersonNames}</span></div>`
							: ""
					}
					${
						invoiceData.coupon_code
							? `<div><span>${t("Coupon:")}</span><span>${
									invoiceData.coupon_code
							  }</span></div>`
							: ""
					}
					${
						isPartiallyPaid(invoiceData, paidAmount)
							? `<div class="partial-status"><span>${t("Status:")}</span><span>${t(
								"PARTIAL PAYMENT"
							  )}</span></div>`
							: ""
					}
				</div>

				<div class="items-table">
					${itemsHtml}
				</div>

				<div class="totals">
					${taxBreakdown}
					${
						invoiceData.discount_amount
							? `
					<div class="total-row" style="color: #28a745;"><span>${t("Additional Discount")}${
						invoiceData.additional_discount_percentage
							? ` (${formatPrintPercentage(invoiceData.additional_discount_percentage, 1)}%)`
							: ""
					}:</span><span>${positiveCreditNote ? "" : "-"}${formatCurrency(
									Math.abs(invoiceData.discount_amount)
							  )}</span></div>`
							: ""
					}
					<div class="total-row grand-total"><span>${t("TOTAL:")}</span><span>${formatCurrency(
		positiveCreditNote ? Math.abs(Number.parseFloat(invoiceData.grand_total) || 0) : invoiceData.grand_total
	)}</span></div>
				</div>

				${
					invoiceData.payments && invoiceData.payments.length > 0
						? `
				<div class="payments">
					<div style="font-weight: bold; margin-bottom: 5px; font-size: 12px;">${t("Payments:")}</div>
					${invoiceData.payments
						.map(
							(p) =>
								`<div class="payment-row"><span>${
									t(p.mode_of_payment)
								}:</span><span>${formatCurrency(
									positiveCreditNote ? Math.abs(Number.parseFloat(p.amount) || 0) : p.amount
								)}</span></div>`
						)
						.join("")}
					<div class="payment-row total-paid"><span>${t("Total Paid:")}</span><span>${formatCurrency(
								positiveCreditNote ? Math.abs(paidAmount) : paidAmount
						  )}</span></div>
					${
						invoiceData.change_amount &&
						(positiveCreditNote ? Math.abs(invoiceData.change_amount) > 0 : invoiceData.change_amount > 0)
							? `<div class="payment-row" style="font-weight: bold; margin-top: 5px;"><span>${t(
									"Change:"
							  )}</span><span>${formatCurrency(
									positiveCreditNote
										? Math.abs(Number.parseFloat(invoiceData.change_amount) || 0)
										: invoiceData.change_amount
							  )}</span></div>`
							: ""
					}
					${
						invoiceData.outstanding_amount &&
						(positiveCreditNote
							? Math.abs(invoiceData.outstanding_amount) > 0
							: invoiceData.outstanding_amount > 0)
							? `<div class="outstanding-row"><span>${t(
									"BALANCE DUE:"
							  )}</span><span>${formatCurrency(
									positiveCreditNote
										? Math.abs(Number.parseFloat(invoiceData.outstanding_amount) || 0)
										: invoiceData.outstanding_amount
							  )}</span></div>`
							: ""
					}
				</div>`
						: ""
				}

				<div class="footer">
					<div style="margin-bottom: 5px;">${invoiceData.footer || t("Thank you for your business!")}</div>
				</div>
				${dgiiReceiptQr}
			</div>`;
}

export function buildReceiptDocumentHTML(invoiceData, { includeControls = false, filename } = {}) {
	const t = translatePrintLabel;
	const controls = includeControls
		? `
			<div class="no-print" style="text-align: center; margin-top: 20px;">
				<button onclick="window.print()" style="padding: 10px 20px; font-size: 14px; cursor: pointer;">${t(
					"Print Receipt"
				)}</button>
				<button onclick="window.close()" style="padding: 10px 20px; font-size: 14px; cursor: pointer; margin-left: 10px;">${t(
					"Close"
				)}</button>
			</div>`
		: "";
	return `
		<!DOCTYPE html>
		<html>
		<head>
			<meta charset="UTF-8">
			<title>${filename || getInvoicePrintFilename(invoiceData)}</title>
			<style>${RECEIPT_STYLES}</style>
		</head>
		<body>
			${buildReceiptHTML(invoiceData)}
			${controls}
		</body>
		</html>`;
}

/**
 * Resolve print format & letterhead from a POS Profile.
 * Returns defaults when the profile lookup fails so callers always get a value.
 */
async function resolvePrintSettings(posProfile, printFormat, letterhead) {
	if (printFormat) return { printFormat, letterhead };

	if (posProfile) {
		try {
			const doc = await call("frappe.client.get", {
				doctype: "POS Profile",
				name: posProfile,
			});
			if (doc) {
				return {
					printFormat: doc.print_format || DEFAULT_PRINT_FORMAT,
					letterhead: letterhead || doc.letter_head || null,
				};
			}
		} catch (err) {
			log.warn("Could not fetch POS Profile print settings:", err);
		}
	}

	return { printFormat: DEFAULT_PRINT_FORMAT, letterhead };
}

// ============================================================================
// Browser printing (opens /printview in a new window)
// ============================================================================

/**
 * Open Frappe's /printview in a new browser window, then set its document title
 * before opening the browser print dialog. Falls back to the receipt template
 * if the popup is blocked.
 */
export async function printInvoice(invoiceData, printFormat = null, letterhead = null) {
	let filename;
	let printableInvoice = invoiceData;
	try {
		if (!printableInvoice?.name) throw new Error("Invalid invoice data");

		printableInvoice = await hydrateLocalOnlyInvoice(printableInvoice);

		// Pending offline / local IDs are not in ERPNext — use embedded receipt HTML.
		if (isLocalOnlyInvoiceName(printableInvoice.name)) {
			if (printableInvoice.items?.length > 0) return printInvoiceCustom(printableInvoice);
			throw new Error(
				__(
					"This offline receipt is no longer in browser storage. Sync the invoice, then print from history."
				)
			);
		}

		const doctype = printableInvoice.doctype || "Sales Invoice";
		const format = printFormat || DEFAULT_PRINT_FORMAT;
		filename = await resolveInvoicePrintFilename(printableInvoice);

		const params = new URLSearchParams({
			doctype,
			name: printableInvoice.name,
			format,
			no_letterhead: letterhead ? 0 : 1,
			_lang: getPrintLanguage(),
			_t: Date.now(),
		});
		if (letterhead) params.append("letterhead", letterhead);

		const printWindow = window.open("about:blank", "_blank", "width=800,height=600");
		if (!printWindow) {
			throw new Error("Popup blocked — check your browser settings.");
		}
		const printViewLoadHandler = () => {
			if (!printWindow.location.href.includes("/printview?")) return;
			printWindow.removeEventListener?.("load", printViewLoadHandler);
			try {
				printWindow.document.title = filename;
				printWindow.focus();
				printWindow.print();
			} catch (error) {
				log.error("Could not set the POS receipt filename before printing:", error);
			}
		};
		printWindow.addEventListener("load", printViewLoadHandler);
		printWindow.location.href = `/printview?${params}`;
		return true;
	} catch (error) {
		log.error("Browser print failed:", error);
		if (isLocalOnlyInvoiceName(invoiceData?.name) && !(invoiceData.items?.length > 0)) {
			throw error;
		}
		if (!isLocalOnlyInvoiceName(printableInvoice?.name) && printableInvoice?.dgii_ecf_type) {
			const [qrResult, expiryResult, issuerResult] = await Promise.allSettled([
				call("pos_next.api.dgii.get_pos_invoice_ecf_qr", {
					invoice_name: printableInvoice.name,
				}),
				call("pos_next.api.dgii.get_pos_invoice_ecf_expiry_date", {
					invoice_name: printableInvoice.name,
				}),
				call("pos_next.api.dgii.get_pos_invoice_issuer_tax_id", {
					invoice_name: printableInvoice.name,
				}),
			]);
			if (qrResult.status === "fulfilled") {
				printableInvoice.dgii_qr = qrResult.value?.message || qrResult.value;
			} else {
				log.warn("Could not load the DGII QR for local receipt fallback:", qrResult.reason?.message || qrResult.reason);
			}
			if (expiryResult.status === "fulfilled") {
				printableInvoice.sequence_expiry_date = expiryResult.value?.message || expiryResult.value;
			} else {
				log.warn(
					"Could not load the e-CF sequence expiry date for local receipt fallback:",
					expiryResult.reason?.message || expiryResult.reason
				);
			}
			if (issuerResult.status === "fulfilled") {
				printableInvoice.company_tax_id = issuerResult.value?.message || issuerResult.value;
			} else {
				log.warn(
					"Could not load the issuer tax ID for local receipt fallback:",
					issuerResult.reason?.message || issuerResult.reason
				);
			}
		}
		return printInvoiceCustom(printableInvoice, filename);
	}
}

/**
 * Fetch an invoice by name, resolve its POS Profile print settings,
 * then open the browser print window.
 */
export async function printInvoiceByName(invoiceName, printFormat = null, letterhead = null) {
	if (isLocalOnlyInvoiceName(invoiceName)) {
		const localDoc = await hydrateLocalOnlyInvoice({ name: invoiceName });
		if (!localDoc.items?.length) {
			throw new Error(
				__(
					"This offline receipt is no longer in browser storage. Complete checkout again or sync, then print from history."
				)
			);
		}
		const settings = await resolvePrintSettings(localDoc.pos_profile, printFormat, letterhead);
		return printInvoice(localDoc, settings.printFormat, settings.letterhead);
	}
	const invoiceDoc = await call("pos_next.api.invoices.get_invoice", {
		invoice_name: invoiceName,
	});
	if (!invoiceDoc) throw new Error("Invoice not found");

	const settings = await resolvePrintSettings(invoiceDoc.pos_profile, printFormat, letterhead);
	return printInvoice(invoiceDoc, settings.printFormat, settings.letterhead);
}

// ============================================================================
// Silent printing (QZ Tray — no browser dialog)
// ============================================================================

export async function silentPrintDoc(doctype, name, printFormat) {
	const result = await call("frappe.www.printview.get_html_and_style", {
		doc: doctype,
		name,
		print_format: printFormat,
		no_letterhead: 1,
		_lang: getPrintLanguage(),
	});

	const html = result?.html || result?.message?.html;
	const style = result?.style || result?.message?.style || "";
	if (!html) throw new Error("Failed to get print HTML from server");

	const fullHTML = `<!DOCTYPE html>
<html>
<head><meta charset="UTF-8"><style>${style}</style></head>
<body>${html}</body>
</html>`;

	await qzPrintHTML(fullHTML);
	return true;
}

/**
 * Fetch the server-rendered print HTML and send it to a thermal printer
 * via QZ Tray. Uses Frappe's get_html_and_style API which returns the
 * print format HTML + its inline styles (standard.css, print style, custom CSS).
 * Note: print.bundle.css (Bootstrap grid/tables) is NOT included — print
 * formats that rely on Bootstrap layout classes may render differently.
 * Paper size and margins are controlled by the QZ Tray config in qzTray.js.
 */
export async function silentPrintInvoice(invoiceName, printFormat = null) {
	if (isLocalOnlyInvoiceName(invoiceName)) {
		const doc = await hydrateLocalOnlyInvoice({ name: invoiceName });
		if (doc.items?.length > 0) return silentPrintInvoiceFromDoc(doc);
		throw new Error(
			__(
				"This offline receipt is no longer in browser storage. Use browser print from the success dialog after checkout."
			)
		);
	}
	const format = printFormat || DEFAULT_PRINT_FORMAT;

	await silentPrintDoc("Sales Invoice", invoiceName, format);
	log.info(`Silent print sent for ${invoiceName}`);
	return true;
}

/**
 * Silent-print a full invoice dict using the same HTML as the offline receipt fallback.
 */
export async function silentPrintInvoiceFromDoc(invoiceData) {
	const fullHTML = buildReceiptDocumentHTML(invoiceData, { includeControls: false });
	await qzPrintHTML(fullHTML);
	log.info(`Silent print (local receipt) for ${invoiceData?.name}`);
	flagOfflineInvoicePrinted(invoiceData?.name);
	return true;
}

/**
 * Try silent print, fall back to browser print on failure.
 * silentPrintInvoice → qzPrintHTML → connect() handles auto-reconnect
 * internally, so no separate connection logic is needed here.
 */
export async function printWithSilentFallback(invoiceData, printFormat = null) {
	const printableInvoice = await hydrateLocalOnlyInvoice(invoiceData);
	const invoiceName = printableInvoice?.name;
	if (!invoiceName) throw new Error("Invalid invoice data — missing name");

	if (isLocalOnlyInvoiceName(invoiceName) && printableInvoice.items?.length > 0) {
		try {
			await silentPrintInvoiceFromDoc(printableInvoice);
			return { method: "silent", success: true };
		} catch (err) {
			log.warn("Silent local receipt failed, falling back to browser:", err?.message || err);
		}
		try {
			printInvoiceCustom(printableInvoice);
			return { method: "browser", success: true };
		} catch (err) {
			log.error("Browser print for local receipt failed:", err);
			return { method: "browser", success: false };
		}
	}

	try {
		await silentPrintInvoice(invoiceName, printFormat);
		return { method: "silent", success: true };
	} catch (err) {
		log.warn("Silent print failed, falling back to browser:", err?.message || err);
	}

	try {
		await printInvoiceByName(invoiceName, printFormat);
		return { method: "browser", success: true };
	} catch (err) {
		log.error("Browser print fallback also failed:", err);
		return { method: "browser", success: false };
	}
}

// ============================================================================
// Hardcoded receipt fallback (used only when /printview popup is blocked)
// ============================================================================

/**
 * Renders the receipt locally in a popup window. Used offline, for pending
 * local-only invoices, and as the fallback when /printview is unavailable.
 */
export function printInvoiceCustom(invoiceData, filename = null) {
	const printWindow = window.open("", "_blank", "width=350,height=600");
	if (!printWindow) {
		log.error("Cannot open print window — popup blocked.");
		throw new Error(__("Popup blocked — check your browser settings."));
	}

	const printContent = buildReceiptDocumentHTML(invoiceData, { includeControls: true, filename });

	printWindow.document.write(printContent);
	printWindow.document.close();
	printWindow.onload = () => {
		setTimeout(() => printWindow.print(), 250);
	};
	flagOfflineInvoicePrinted(invoiceData?.name);
	return true;
}
