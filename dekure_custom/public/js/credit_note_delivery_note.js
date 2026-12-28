(function () {
	"use strict";

	frappe.ui.form.on("Sales Invoice", {
		refresh(frm) {
			if (frm.doc.docstatus !== 1 || !frm.doc.is_return) return;
			// Refresh can run more than once; keep one menu action only.
			frm.page.remove_inner_button(__("Delivery Note"), __("Create"));
			frm.add_custom_button(
				__("Delivery Note"),
				() => frappe.model.open_mapped_doc({
					method: "dekure_custom.replacement_delivery_note.make_delivery_note_from_credit_note",
					frm,
					args: { source_name: frm.doc.name },
				}),
				__("Create")
			);
		}
	});
})();
