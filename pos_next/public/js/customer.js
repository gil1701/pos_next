// Copyright (c) 2026, BrainWise and contributors
// For license information, please see license.txt

frappe.ui.form.on("Customer", {
	refresh(frm) {
		const dgiiFields = [
			"custom_dgii_trade_name",
			"custom_dgii_taxpayer_status",
			"custom_dgii_economic_activity",
			"custom_dgii_tax_regime",
			"custom_dgii_business_start_date",
		];
		frm.toggle_display(dgiiFields, false);
		frappe.call({
			method: "dgii_encf.dgii_encf.doctype.ecf_settings.ecf_settings.get_electronic_invoicing_status",
		}).then((response) => {
			frm.toggle_display(dgiiFields, response.message?.enabled === true);
		}, () => {
			frm.toggle_display(dgiiFields, false);
		});

		frm.set_query("custom_district", () => {
			return {
				filters: {
					governorate: frm.doc.custom_governorate || "",
				},
			};
		});
	},

	custom_governorate(frm) {
		if (frm.doc.custom_district) {
			frm.set_value("custom_district", null);
		}
	},
});
