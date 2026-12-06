export function mapExpenseOptions(accounts = []) {
	return accounts.map((account) => ({
		label: account.expense_name || account.account_name || account.name,
		subtitle: account.expense_category_id
			? `${account.account_name || account.name} · ${account.name}`
			: account.account_name
				? account.name
				: "",
		value: account.expense_category_id || account.name,
		expense_account: account.name,
		expense_category_id: account.expense_category_id || "",
		expense_category: account.expense_name || account.account_name || account.name,
	}));
}