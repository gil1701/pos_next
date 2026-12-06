frappe.ui.form.on("POS Settings", {
	setup(frm) {
		frm.set_query("allowed_locales", () => ({
			filters: {
				name: ["in", ["en", "es"]],
			},
		}))
	},
})
