(function () {
	"use strict";

	function esc(value) {
		return frappe.utils.escape_html(value == null ? "" : String(value));
	}

	function openVisitDialog(frm) {
		frappe.call({
			method: "dekure_custom.maintenance_schedule.get_pending_visit_rows",
			args: { source_name: frm.doc.name },
			callback: function (response) {
				const rows = response.message || [];
				if (!rows.length) {
					frappe.msgprint(__("There are no pending scheduled activities."));
					return;
				}

				const byItem = {};
				rows.forEach((row) => (byItem[row.item_name] ||= []).push(row));
				const tableRows = rows
					.map(function (row) {
						const options = byItem[row.item_name]
							.map(
								(option) =>
									`<option value="${esc(option.id)}" ${option.id === row.id ? "selected" : ""}>${esc(option.scheduled_date_label)}${option.serial_no ? ` — ${esc(option.serial_no)}` : ""}</option>`
							)
							.join("");
						return `<tr>
							<td><input type="checkbox" class="dekure-visit-row" data-row="${esc(row.id)}"></td>
							<td>${esc(row.item_name)}${row.item_code ? `<div class="text-muted small">${esc(row.item_code)}</div>` : ""}${row.serial_no ? `<div class="text-muted small">${esc(row.serial_no)}</div>` : ""}</td>
							<td><select class="form-control form-control-sm dekure-visit-date" data-row="${esc(row.id)}">${options}</select></td>
						</tr>`;
					})
					.join("");

				const dialog = new frappe.ui.Dialog({
					title: __("Enter Visit Details"),
					fields: [
						{
							fieldtype: "HTML",
							fieldname: "visit_rows",
							options: `<div class="mb-2"><label><input type="checkbox" class="dekure-visit-select-all"> ${__("Select All")}</label></div><div class="table-responsive"><table class="table table-bordered"><thead><tr><th></th><th>${__("Item Name")}</th><th>${__("Scheduled Date")}</th></tr></thead><tbody>${tableRows}</tbody></table></div>`,
						},
					],
					primary_action_label: __("Create Visit"),
					primary_action: function () {
						const selected = [];
						dialog.$wrapper.find(".dekure-visit-row:checked").each(function () {
							const row = dialog.$wrapper.find(`.dekure-visit-date[data-row="${CSS.escape(this.dataset.row)}"]`).val();
							if (row) selected.push(row);
						});
						if (!selected.length) {
							frappe.msgprint(__("Select at least one scheduled item."));
							return;
						}
						frappe.call({
							method: "dekure_custom.maintenance_schedule.make_maintenance_visit_multiple",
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
				dialog.$wrapper.on("change", ".dekure-visit-select-all", function () {
					dialog.$wrapper.find(".dekure-visit-row").prop("checked", this.checked);
				});
				dialog.show();
			},
		});
	}

	function setSerialQuery(frm) {
		frm.set_query("custom_serial_no", "items", function (doc, cdt, cdn) {
			const row = locals[cdt][cdn];
			return {
				query: "dekure_custom.maintenance_schedule.serial_no_query",
				filters: { item_code: row.item_code, customer: doc.customer },
			};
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
			if (frm.doc.docstatus !== 1) return;
			frm.page.remove_inner_button(__("Maintenance Visit"), __("Create"));
			if (frm.doc.schedules.some((row) => row.completion_status === "Pending")) {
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
