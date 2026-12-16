(function () {
	"use strict";
	if (frappe.__dekureSerialBatchButtonRegistered) return;
	frappe.__dekureSerialBatchButtonRegistered = true;

	const BUTTON_FIELD = "add_serial_batch_bundle";
	const BOUND_FLAG = "dekureSerialBatchHandler";

	function bind_button(grid_row) {
		const control = grid_row.on_grid_fields_dict?.[BUTTON_FIELD];
		const button = control?.$input;
		if (!button || button.data(BOUND_FLAG)) return;
		const frm = grid_row.frm || cur_frm;

		// ControlButton normally triggers this same event. Replace only its
		// listener so the visible customized button remains unchanged while the
		// standard controller receives the exact child row context.
		button.off("click").on("click.dekureSerialBatch", function () {
			const row = grid_row.doc;
			if (!row) return;

			if (frm.script_manager.has_handlers(BUTTON_FIELD, row.doctype)) {
				frm.script_manager.trigger(BUTTON_FIELD, row.doctype, row.name);
				return;
			}

			// Keep compatibility with the standard controller's legacy method
			// registration if a site has not exposed it through the handler list.
			const standard_handler = frm.cscript?.[BUTTON_FIELD];
			if (typeof standard_handler === "function") {
				standard_handler.call(frm.cscript, frm.doc, row.doctype, row.name);
			}
		});
		button.data(BOUND_FLAG, true);
	}

	function bind_grid(frm) {
		const table_field = frm.fields_dict.items || frm.fields_dict.stock_items;
		const grid = table_field?.grid;
		if (!grid) return;

		(grid.grid_rows || []).forEach(bind_button);
		$(frm.wrapper)
			.off("grid-row-render.dekureSerialBatch")
			.on("grid-row-render.dekureSerialBatch", function (_event, grid_row) {
				if (grid_row?.grid === grid) bind_button(grid_row);
			});
	}

	["Purchase Receipt", "Purchase Invoice", "Stock Entry", "Stock Reconciliation"].forEach(
		(doctype) => frappe.ui.form.on(doctype, { refresh: bind_grid })
	);
})();
