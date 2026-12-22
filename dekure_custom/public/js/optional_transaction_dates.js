(function () {
	"use strict";

	function keep_delivery_date_optional(frm) {
		frm.set_df_property("delivery_date", "reqd", 0);
		frm.set_df_property("delivery_date", "mandatory_depends_on", "");
		const table = frm.fields_dict.items;
		if (!table || !table.grid) return;
		table.grid.toggle_reqd("delivery_date", false);
		table.grid.update_docfield_property("delivery_date", "reqd", 0);
		table.grid.update_docfield_property("delivery_date", "mandatory_depends_on", "");
	}

	frappe.ui.form.on("Sales Order", {
		setup: keep_delivery_date_optional,
		onload: keep_delivery_date_optional,
		refresh: keep_delivery_date_optional,
		skip_delivery_note: keep_delivery_date_optional,
		order_type: keep_delivery_date_optional,
		items_add: keep_delivery_date_optional,
	});
})();
