"""Maintenance Schedule serial-number selector customization only."""

from __future__ import annotations

import frappe
from frappe import _
from erpnext.maintenance.doctype.maintenance_schedule.maintenance_schedule import MaintenanceSchedule


SERIAL_FIELD_CONFIG = {
	"fieldname": "custom_serial_no",
	"fieldtype": "Link",
	"label": "Serial No",
	"options": "Serial No",
	"insert_after": "serial_no",
	"module": "Dekure Custom",
}


def ensure_serial_selector_customization():
	"""Expose the existing safe Link selector while retaining ERPNext serial storage."""
	from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	create_custom_fields(
		{"Maintenance Schedule Item": [SERIAL_FIELD_CONFIG]},
		ignore_validate=True,
		update=True,
	)
	make_property_setter("Maintenance Schedule Item", "serial_no", "hidden", 1, "Check")
	frappe.clear_cache(doctype="Maintenance Schedule Item")
	frappe.db.updatedb("Maintenance Schedule Item")


def _sync_serial_selection(doc):
	for item in doc.get("items") or []:
		selected = item.get("custom_serial_no")
		if selected:
			serial_item = frappe.db.get_value("Serial No", selected, "item_code")
			if not serial_item:
				frappe.throw(_("Serial No {0} does not exist.").format(frappe.bold(selected)))
			if serial_item != item.item_code:
				frappe.throw(
					_("Serial No {0} does not belong to Item {1}.").format(
						frappe.bold(selected), frappe.bold(item.item_code)
					)
				)
			item.serial_no = selected
			continue

		# Preserve legacy/multi-value standard text unless an app-selected value
		# was intentionally cleared.
		if item.get("serial_no") and item.name and frappe.db.get_value(
			"Maintenance Schedule Item", item.name, "custom_serial_no"
		):
			item.serial_no = ""


class DekureMaintenanceSchedule(MaintenanceSchedule):
	def validate(self):
		_sync_serial_selection(self)
		super().validate()

	@frappe.whitelist()
	def generate_schedule(self):
		_sync_serial_selection(self)
		result = super().generate_schedule()
		from dekure_custom.service_items import copy_schedule_service_items

		copy_schedule_service_items(self)
		return result


@frappe.whitelist()
def serial_no_query(doctype, txt, searchfield, start, page_len, filters=None):
	filters = frappe.parse_json(filters or "{}")
	item_code = filters.get("item_code")
	if not item_code:
		return []

	serial_filters = {"item_code": item_code}
	if filters.get("customer"):
		serial_filters["customer"] = ["in", [filters["customer"], ""]]
	pattern = f"%{txt or ''}%"
	return frappe.get_list(
		"Serial No",
		filters=serial_filters,
		or_filters=[["name", "like", pattern], ["serial_no", "like", pattern]],
		fields=["name", "serial_no"],
		order_by="name asc",
		limit_start=int(start or 0),
		limit_page_length=int(page_len or 20),
		as_list=True,
	)
