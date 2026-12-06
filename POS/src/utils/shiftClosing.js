export function initializeClosingPayments(payments) {
	if (!Array.isArray(payments)) return []

	return payments.map((payment) => ({
		...payment,
		closing_amount: "",
		difference: 0,
		_touched: false,
	}))
}

export function areClosingAmountsEntered(payments) {
	if (!Array.isArray(payments)) return false

	return payments.every(
		(payment) =>
			payment._touched &&
			payment.closing_amount !== null &&
			payment.closing_amount !== undefined &&
			payment.closing_amount !== "",
	)
}
