(function () {
	"use strict";

	function set_schedule_service_query(frm) {
		frm.set_query("custom_service_item", "items", function () {
			return {
				filters: {
					item_group: "Services",
				},
			};
		});
	}

	frappe.ui.form.on("Maintenance Schedule", {
		setup: set_schedule_service_query,
	});

	frappe.ui.form.on("Maintenance Visit", {
		refresh: function (frm) {
			if (frm.is_new() || frm.doc.docstatus === 2 || !frappe.model.can_create("Sales Invoice")) return;
			if (!(frm.doc.purposes || []).some((row) => row.custom_service_item)) return;
			frm.page.add_inner_button(__("Sales Invoice"), function () {
				frappe.call({
					method: "dekure_custom.service_items.make_sales_invoice_from_visit",
					args: { source_name: frm.doc.name },
					callback: function (result) {
						if (!result.exc) {
							frappe.model.sync(result.message);
							frappe.set_route("Form", result.message.doctype, result.message.name);
						}
					},
				});
			});
		},
	});
})();
