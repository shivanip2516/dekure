(function () {
	"use strict";

	function clear_delivery_date_requirement(field) {
		if (!field || !field.df) return;
		field.df.reqd = 0;
		field.df.mandatory_depends_on = "";
		field.refresh && field.refresh();
	}

	function keep_grid_row_delivery_date_optional(frm, grid_row) {
		if (!grid_row || !grid_row.grid || grid_row.grid.df.fieldname !== "items") return;

		(grid_row.grid.docfields || []).forEach((df) => {
			if (df.fieldname === "delivery_date") {
				df.reqd = 0;
				df.mandatory_depends_on = "";
			}
		});
		(grid_row.docfields || []).forEach((df) => {
			if (df.fieldname === "delivery_date") {
				df.reqd = 0;
				df.mandatory_depends_on = "";
			}
		});

		clear_delivery_date_requirement(grid_row.on_grid_fields_dict?.delivery_date);
		clear_delivery_date_requirement(grid_row.grid_form?.fields_dict?.delivery_date);
		grid_row.set_field_property && grid_row.set_field_property("delivery_date", "reqd", 0);
	}

	function keep_delivery_date_optional(frm) {
		frm.set_df_property("delivery_date", "reqd", 0);
		frm.set_df_property("delivery_date", "mandatory_depends_on", "");
		const table = frm.fields_dict.items;
		if (!table || !table.grid) return;
		table.grid.toggle_reqd("delivery_date", false);
		table.grid.update_docfield_property("delivery_date", "reqd", 0);
		table.grid.update_docfield_property("delivery_date", "mandatory_depends_on", "");
		(table.grid.grid_rows || []).forEach((grid_row) =>
			keep_grid_row_delivery_date_optional(frm, grid_row)
		);
	}

	function bind_grid_row_render(frm) {
		if (!frm.wrapper || frm.__dekure_delivery_date_grid_bound) return;
		frm.__dekure_delivery_date_grid_bound = true;
		$(frm.wrapper).on("grid-row-render.dekure_optional_delivery_date", (event, grid_row) => {
			keep_grid_row_delivery_date_optional(frm, grid_row);
		});
	}

	frappe.ui.form.on("Sales Order", {
		setup(frm) {
			bind_grid_row_render(frm);
			keep_delivery_date_optional(frm);
		},
		onload: keep_delivery_date_optional,
		refresh(frm) {
			bind_grid_row_render(frm);
			keep_delivery_date_optional(frm);
		},
		skip_delivery_note: keep_delivery_date_optional,
		order_type: keep_delivery_date_optional,
		items_add: keep_delivery_date_optional,
		items_on_form_rendered(frm) {
			keep_delivery_date_optional(frm);
			keep_grid_row_delivery_date_optional(frm, frm.cur_grid);
		},
	});

	frappe.ui.form.on("Sales Order Item", {
		form_render(frm, cdt, cdn) {
			const grid = frm.fields_dict.items?.grid;
			keep_grid_row_delivery_date_optional(frm, grid?.grid_rows_by_docname?.[cdn]);
		},
		item_code(frm, cdt, cdn) {
			const grid = frm.fields_dict.items?.grid;
			keep_grid_row_delivery_date_optional(frm, grid?.grid_rows_by_docname?.[cdn]);
		},
	});
})();
