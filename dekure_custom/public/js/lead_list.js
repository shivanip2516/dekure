(() => {
	const settings = frappe.listview_settings["Lead"];
	const original_indicator = settings.get_indicator;
	settings.get_indicator = function (doc) {
		if (doc.status === "Dead Lead") {
			return [__(doc.status), "gray", "status,=," + doc.status];
		}
		return original_indicator
			? original_indicator.call(this, doc)
			: [__(doc.status), frappe.utils.guess_colour(doc.status), "status,=," + doc.status];
	};
	const original_onload = settings.onload;
	const activity_field = {
		fieldname: "last_activity_update",
		fieldtype: "Small Text",
		label: "Last Activity Update",
		parent: "Lead",
		read_only: 1,
		hidden: 0,
		// It is computed by the report endpoint, not a database column.
		is_virtual: false,
	};

	settings.onload = function (listview) {
		original_onload?.call(this, listview);
		if (listview.view_name !== "Report" || listview.dekure_activity_configured) return;
		listview.dekure_activity_configured = true;
		listview.method = "dekure_custom.overrides.report.get_lead_reportview";

		// ReportView's picker reads DocType metadata, while the value itself is
		// supplied by the custom endpoint. Register only a client-side Lead
		// docfield so the standard Pick Columns dialog can offer it.
		frappe.meta.docfield_map.Lead = frappe.meta.docfield_map.Lead || {};
		frappe.meta.docfield_map.Lead.last_activity_update = activity_field;

		const get_columns_for_picker = listview.get_columns_for_picker;
		listview.get_columns_for_picker = function () {
			const columns = get_columns_for_picker.call(this);
			const lead_columns = columns.Lead || [];
			if (!lead_columns.some((column) => column.fieldname === activity_field.fieldname)) {
				lead_columns.push(activity_field);
			}
			columns.Lead = lead_columns;
			return columns;
		};

		// Remove columns created by the previous fixed Notes/Last Activity
		// implementation. A user-selected `last_activity_update` remains intact.
		const setup_columns = listview.setup_columns;
		listview.setup_columns = function () {
			this.fields = (this.fields || []).filter(
				(field) => !["_lead_notes", "_last_activity_update"].includes(field[0])
			);
			setup_columns.call(this);
		};
	};
})();
