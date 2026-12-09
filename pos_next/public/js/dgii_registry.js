frappe.ui.form.on("POS DGII Registry", {
	refresh(frm) {
		const callRegistryAction = (method, successMessage) => {
			frappe.call({
				method: `pos_next.dgii_registry_sync.${method}`,
				freeze: true,
				callback(response) {
					const result = response.message || {};
					frappe.show_alert({ message: result.message || successMessage, indicator: "blue" });
					frm.reload_doc();
				},
			});
		};

		const registryImported = Number(frm.doc.record_count || 0) > 0;
		frm.add_custom_button(
			registryImported ? __("Update DGII list") : __("Download DGII list"),
			() => callRegistryAction("start_dgii_registry_update", __("DGII download queued.")),
			__("Actions")
		);
		if (frm.doc.automatic_updates) {
			frm.add_custom_button(
				__("Pause DGII updates"),
				() => callRegistryAction("pause_dgii_registry_updates", __("DGII updates paused.")),
				__("Actions")
			);
		} else if (frm.doc.download_status !== "Pausing") {
			frm.add_custom_button(
				__("Resume DGII updates"),
				() => callRegistryAction("resume_dgii_registry_updates", __("DGII updates resumed.")),
				__("Actions")
			);
		}

		if (frm.doc.source_file) {
			frm.add_custom_button(
				__("Import DGII registry"),
				() => {
					const confirmMessage = frm.doc.record_count
						? __(
								"This replaces the current local registry ({0} records). Continue?",
								[frm.doc.record_count]
							)
						: __("Import the attached official DGII taxpayer list?");

					frappe.confirm(confirmMessage, () => {
						frappe.call({
							method: "pos_next.api.dgii.import_taxpayer_registry",
							args: { file_url: frm.doc.source_file },
							freeze: true,
							freeze_message: __("Importing DGII taxpayer list..."),
							callback(response) {
								const result = response.message || {};
								frappe.msgprint(result.message || __("DGII registry imported."));
								frm.reload_doc();
							},
						});
					});
				},
				__("Actions")
			);
		}

		if (["Queued", "Downloading", "Importing", "Pausing"].includes(frm.doc.download_status)) {
			setTimeout(() => {
				if (cur_frm === frm && !frm.is_dirty()) frm.reload_doc();
			}, 5000);
		}
	},
});