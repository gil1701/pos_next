export function getPrintLanguage() {
	try {
		return (
			globalThis.localStorage?.getItem("pos_next_language") ||
			globalThis.frappe?.boot?.lang ||
			"en"
		);
	} catch {
		return globalThis.frappe?.boot?.lang || "en";
	}
}

const SPANISH_PRINT_LABELS = {
	"(FREE)": "(GRATIS)",
	"BALANCE DUE:": "SALDO PENDIENTE:",
	"Change:": "Cambio:",
	"Coupon:": "Cupón:",
	"Customer:": "Cliente:",
	"Date:": "Fecha:",
	Discount: "Descuento",
	"Electronic fiscal receipt": "Comprobante fiscal electrónico",
	"e-NCF:": "e-NCF:",
	"Friends & Family discount": "Descuento de amigos y familiares",
	"Invoice #:": "Factura n.º:",
	"Invoice - {0}": "Factura - {0}",
	"Legal name:": "Razón social:",
	"OFFLINE — PENDING SYNC": "SIN CONEXIÓN — PENDIENTE DE SINCRONIZAR",
	"PARTIAL PAYMENT": "PAGO PARCIAL",
	"Payments:": "Pagos:",
	"Print Receipt": "Imprimir recibo",
	"Sales Person": "Vendedor",
	"Serial No:": "N.º de serie:",
	"Status:": "Estado:",
	"Subtotal:": "Subtotal:",
	"TAX INVOICE": "FACTURA FISCAL",
	"Tax ID:": "RNC/Cédula:",
	"Tax types:": "Tipos de impuesto:",
	"TOTAL:": "TOTAL:",
	"Tax:": "Impuesto:",
	"Total taxes:": "Total impuestos:",
	"Thank you for your business!": "¡Gracias por su preferencia!",
	"Total Paid:": "Total pagado:",
	"Additional Discount": "Descuento adicional",
	Close: "Cerrar",
	Cash: "Efectivo",
	Card: "Tarjeta",
	"Credit Card": "Tarjeta de crédito",
	"Debit Card": "Tarjeta de débito",
	"Bank Transfer": "Transferencia bancaria",
	Wallet: "Billetera",
};

/** Translate receipt labels locally so printing does not depend on async POS catalogs. */
export function translatePrintLabel(source, replace) {
	const language = getPrintLanguage().toLowerCase().split(/[-_]/)[0];
	const translator = globalThis.__;
	let translated = language === "es" ? SPANISH_PRINT_LABELS[source] || source : source;

	if (translated === source && typeof translator === "function") {
		translated = translator(source, replace);
	}

	if (replace) {
		translated = translated.replace(/{(\d+)}/g, (_, index) => replace[index] ?? _);
	}

	return translated;
}