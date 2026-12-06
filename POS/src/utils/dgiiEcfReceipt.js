const ECF_TYPE_LABELS = {
	31: "Factura de Crédito Fiscal Electrónica",
	32: "Factura de Consumo Electrónica",
	34: "Nota de Crédito Electrónica",
	44: "Comprobante Electrónico para Regímenes Especiales",
	45: "Comprobante Electrónico Gubernamental",
};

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

export function buildDgiiReceiptSection(invoiceData, translate = (label) => label) {
	const ecfType = String(invoiceData?.dgii_ecf_type ?? "").trim();
	if (!ecfType) return "";

	const typeLabel = ECF_TYPE_LABELS[ecfType];
	const rows = [
		`<div><strong>${typeLabel ? escapeHtml(typeLabel) : `e-CF ${escapeHtml(ecfType)}`}</strong></div>`,
	];

	if (invoiceData.dgii_encf) {
		rows.push(
			`<div><span>${translate("e-NCF:")}</span><span>${escapeHtml(invoiceData.dgii_encf)}</span></div>`
		);
	}
	if (invoiceData.sequence_expiry_date) {
		rows.push(
			`<div><span>Vencimiento de secuencia:</span><span>${escapeHtml(invoiceData.sequence_expiry_date)}</span></div>`
		);
	}
	if (ecfType === "34") {
		const modifiedInvoice = invoiceData.dgii_modified_invoice || invoiceData.return_against;
		if (modifiedInvoice) {
			rows.push(
				`<div><span>${translate("Modified invoice:")}</span><span>${escapeHtml(modifiedInvoice)}</span></div>`
			);
		}
		if (invoiceData.dgii_modified_ecf_encf) {
			rows.push(
				`<div><span>${translate("Modified e-NCF:")}</span><span>${escapeHtml(invoiceData.dgii_modified_ecf_encf)}</span></div>`
			);
		}
	}

	const grandTotal = Number.parseFloat(invoiceData?.grand_total) || 0;
	if (ecfType !== "32" || grandTotal >= 250000) {
		if (invoiceData.customer_name) {
			rows.push(
				`<div><span>${translate("Legal name:")}</span><span>${escapeHtml(invoiceData.customer_name)}</span></div>`
			);
		}
		if (invoiceData.tax_id) {
			rows.push(
				`<div><span>${translate("Tax ID:")}</span><span>${escapeHtml(invoiceData.tax_id)}</span></div>`
			);
		}
	}

	return rows.join("");
}

export function buildDgiiIssuerSection(invoiceData) {
	const ecfType = String(invoiceData?.dgii_ecf_type ?? "").trim();
	const issuerTaxId = invoiceData?.company_tax_id;
	if (!ecfType || !issuerTaxId) return "";

	return `<div style="font-size:11px; margin-bottom:4px;"><strong>RNC emisor:</strong> ${escapeHtml(issuerTaxId)}</div>`;
}

export function buildDgiiReceiptQr(invoiceData) {
	const qrDataUri = String(invoiceData?.dgii_qr?.qr_data_uri ?? "");
	if (!/^data:image\/svg\+xml;base64,[A-Za-z0-9+/]+={0,2}$/.test(qrDataUri)) return "";

	const details = invoiceData.dgii_qr;
	return `<div style="text-align:center; page-break-inside:avoid; margin-top:5mm; margin-bottom:20mm;">
		<div style="display:inline-block; padding:3mm; background:#fff;">
			<img src="${escapeHtml(qrDataUri)}" alt="Código QR de consulta DGII" style="display:block; width:22mm; height:22mm; object-fit:contain;">
		</div>
		<div style="font-size:9px;">Código de seguridad: ${escapeHtml(details.security_code)}</div>
		<div style="font-size:9px;">Fecha de firma digital: ${escapeHtml(details.signature_datetime)}</div>
	</div>`;
}