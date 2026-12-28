(function () {
	"use strict";

	function refresh_delivered_serials(frm) {
		if (frm.is_new() || !frm.doc.name) return;
		frappe.call({
			method: "dekure_custom.serial_traceability.get_delivered_serials_for_invoice",
			args: { invoice_name: frm.doc.name },
			callback: function (result) {
				if (result.exc || !result.message) return;
				let changed = false;
				(frm.doc.items || []).forEach((row) => {
					if (Object.prototype.hasOwnProperty.call(result.message, row.name)) {
						const resolved = result.message[row.name] || "";
						if (row.custom_delivered_serial_nos !== resolved) {
						// Do not mark submitted documents dirty just to render a read-only value.
							row.custom_delivered_serial_nos = resolved;
							changed = true;
						}
					}
				});
				if (changed) frm.refresh_field("items");
			},
		});
	}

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

	frappe.ui.form.on("Sales Invoice", {
		refresh: refresh_delivered_serials,
	});
})();
