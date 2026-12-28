(function () {
	"use strict";

	function setSerialQuery(frm) {
		frm.set_query("custom_serial_no", "items", function (doc, cdt, cdn) {
			const row = locals[cdt][cdn];
			return {
				query: "dekure_custom.maintenance_schedule.serial_no_query",
				filters: { item_code: row.item_code, customer: doc.customer },
			};
		});
	}

	function openVisitDialog(frm) {
		frappe.call({
			method: "dekure_custom.service_items.get_pending_visit_rows",
			args: { source_name: frm.doc.name },
			callback: function (response) {
				const rows = response.message || [];
				if (!rows.length) {
					frappe.msgprint(__("There are no pending scheduled activities."));
					return;
				}

				const dialog = new frappe.ui.Dialog({
					title: __("Enter Visit Details"),
					size: "extra-large",
					fields: [
						{ fieldtype: "Check", fieldname: "select_all", label: __("Select All") },
						{
							fieldtype: "Table",
							fieldname: "visit_rows",
							label: __("Scheduled Activities"),
							data: rows.map((row) => ({
								name: row.id,
								detail_reference: row.detail_reference,
								item_name: row.item_name,
								service_item: row.service_item || "",
								serial_no: row.serial_no,
								scheduled_date: row.scheduled_date,
								status: row.status || "Active",
								__checked: 0,
							})),
							cannot_add_rows: true,
							cannot_delete_rows: true,
							in_place_edit: false,
							fields: [
								{ fieldtype: "Data", fieldname: "item_name", label: __("Item Name"), in_list_view: 1, read_only: 1 },
								{ fieldtype: "Data", fieldname: "service_item", label: __("Service Item"), in_list_view: 1, read_only: 1 },
								{ fieldtype: "Data", fieldname: "serial_no", label: __("Serial Number"), in_list_view: 1, read_only: 1 },
								{ fieldtype: "Date", fieldname: "scheduled_date", label: __("Scheduled Date"), in_list_view: 1, read_only: 1 },
								{ fieldtype: "Data", fieldname: "status", label: __("Status"), in_list_view: 1, read_only: 1 },
							],
						},
					],
					primary_action_label: __("Create Visit"),
					primary_action: function () {
						const selected = dialog.fields_dict.visit_rows.grid
							.get_selected_children()
							.map((row) => row.name);
						if (!selected.length) {
							frappe.msgprint(__("Select at least one scheduled item."));
							return;
						}
						frappe.call({
							method: "dekure_custom.service_items.make_maintenance_visit_multiple",
							args: { source_name: frm.doc.name, selected_rows: JSON.stringify(selected) },
							callback: function (result) {
								if (!result.exc) {
									frappe.model.sync(result.message);
									frappe.set_route("Form", result.message.doctype, result.message.name);
									dialog.hide();
								}
							},
						});
					},
				});
				const grid = dialog.fields_dict.visit_rows.grid;
				grid.wrapper.on("click", ".grid-row-check", function () {
					const row = $(this).closest(".grid-row").data("grid_row")?.doc;
					if (row?.status === "Returned") {
						row.__checked = 0;
						$(this).prop("checked", false);
						frappe.show_alert({ message: __("Returned items cannot be scheduled for a new Maintenance Visit."), indicator: "orange" });
					}
				});
				dialog.fields_dict.select_all.$input.on("change", function () {
					grid.data.forEach((row) => (row.__checked = this.checked && row.status !== "Returned" ? 1 : 0));
					grid.refresh();
				});
				grid.wrapper.on("click", ".grid-row-check", function () {
					setTimeout(function () {
						const allSelected = grid.data.length > 0 && grid.get_selected_children().length === grid.data.length;
						dialog.fields_dict.select_all.$input.prop("checked", allSelected);
					}, 0);
				});
				dialog.show();
			},
		});
	}

	frappe.ui.form.on("Maintenance Schedule", {
		setup: setSerialQuery,
		onload: function (frm) {
			(frm.doc.items || []).forEach(function (row) {
				if (row.serial_no && !row.custom_serial_no && !String(row.serial_no).includes("\n")) {
					row.custom_serial_no = row.serial_no;
				}
			});
			frm.refresh_field("items");
		},
		refresh: function (frm) {
			if (frm.doc.docstatus === 0) {
				frm.add_custom_button(__("Sales Invoice"), function () {
					erpnext.utils.map_current_doc({
						method: "dekure_custom.maintenance_schedule.make_maintenance_schedule_from_sales_invoice",
						source_doctype: "Sales Invoice",
						target: frm,
						setters: { customer: frm.doc.customer || undefined },
						get_query_filters: { docstatus: 1, is_return: 0 },
					});
				}, __("Get Items From"));
			}
			if (frm.doc.docstatus !== 1) return;
			frm.page.remove_inner_button(__("Maintenance Visit"), __("Create"));
			if ((frm.doc.schedules || []).some((row) => row.completion_status === "Pending")) {
				frm.add_custom_button(__("Maintenance Visit"), () => openVisitDialog(frm), __("Create"));
			}
		},
	});

	frappe.ui.form.on("Maintenance Schedule Item", {
		item_code: function (frm, cdt, cdn) {
			const row = locals[cdt][cdn];
			if (row.custom_serial_no) {
				frappe.db.get_value("Serial No", row.custom_serial_no, "item_code", function (result) {
					if (!result || result.item_code !== row.item_code) {
						frappe.model.set_value(cdt, cdn, "custom_serial_no", "");
					}
				});
			}
		},
	});
})();
