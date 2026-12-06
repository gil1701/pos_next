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

export function buildReceiptItemCodeMarkup(itemCode) {
	if (itemCode == null || itemCode === "") return "";
	return `<div class="item-code">${escapeHtml(itemCode)}</div>`;
}