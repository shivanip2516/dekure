(function () {
	"use strict";

	frappe.ui.form.on("Sales Order", {
		refresh(frm) {
			if (frm.doc.docstatus !== 1 || !frappe.model.can_create("Delivery Note")) return;
			frappe.call({
				method: "dekure_custom.replacement_delivery_note.get_eligible_replacement_items",
				args: { source_name: frm.doc.name },
				callback(r) {
					if (r.exc || !r.message || !r.message.length) return;
					frm.add_custom_button(
						__("Replacement Delivery Note"),
						() => frappe.model.open_mapped_doc({
							method: "dekure_custom.replacement_delivery_note.make_replacement_delivery_note",
							frm,
						}),
						__("Create")
					);
				}
			});
		}
	});
})();
