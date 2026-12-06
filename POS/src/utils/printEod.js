import { silentPrintDoc } from "./printInvoice";
import { getPrintLanguage } from "./printLanguage";

const EOD_PRINT_FORMAT = "POS Next EOD Report";

export async function printEODReport(closingShiftName) {
	await silentPrintDoc("POS Closing Shift", closingShiftName, EOD_PRINT_FORMAT);
}

export function printEODReportInBrowser(closingShiftName) {
	const params = new URLSearchParams({
		doctype: "POS Closing Shift",
		name: closingShiftName,
		format: EOD_PRINT_FORMAT,
		no_letterhead: 1,
		_lang: getPrintLanguage(),
		trigger_print: 1,
		_t: Date.now(),
	});

	const printWindow = window.open(`/printview?${params}`, "_blank", "width=800,height=600");
	if (!printWindow) {
		throw new Error("Popup blocked — allow pop-ups for this site and retry.");
	}

	return true;
}
