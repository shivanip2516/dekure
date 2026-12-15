"""Multi-row Maintenance Schedule to Maintenance Visit mapping."""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import formatdate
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
	"""Expose a safe Link selector while retaining ERPNext's serial text storage."""
	from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	create_custom_fields(
		{"Maintenance Schedule Item": [SERIAL_FIELD_CONFIG]},
		ignore_validate=True,
		update=True,
	)
	make_property_setter(
		"Maintenance Schedule Item", "serial_no", "hidden", 1, "Check"
	)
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

		# Preserve legacy/multi-value standard text unless this row previously
		# had an app-selected value that the user intentionally cleared.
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
		return super().generate_schedule()


def _get_submitted_schedule(source_name):
	frappe.has_permission("Maintenance Schedule", "read", source_name, throw=True)
	schedule = frappe.get_doc("Maintenance Schedule", source_name)
	if schedule.docstatus != 1:
		frappe.throw(_("Only submitted Maintenance Schedules can create visits."))
	return schedule


def _eligible_rows(schedule):
	item_names = {item.item_name for item in schedule.items}
	return [
		row
		for row in schedule.schedules
		if row.completion_status == "Pending" and row.item_name in item_names
	]


@frappe.whitelist()
def get_pending_visit_rows(source_name):
	schedule = _get_submitted_schedule(source_name)
	return [
		{
			"id": row.name,
			"item_name": row.item_name,
			"item_code": row.item_code,
			"serial_no": row.serial_no,
			"scheduled_date": row.scheduled_date,
			"scheduled_date_label": formatdate(row.scheduled_date, "dd-MM-yyyy"),
		}
		for row in _eligible_rows(schedule)
	]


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


@frappe.whitelist()
def make_maintenance_visit_multiple(source_name, selected_rows):
	schedule = _get_submitted_schedule(source_name)
	selected_rows = frappe.parse_json(selected_rows or "[]")
	selected_rows = list(dict.fromkeys(selected_rows))
	if not selected_rows:
		frappe.throw(_("Select at least one scheduled item."))

	eligible = {row.name: row for row in _eligible_rows(schedule)}
	missing = [row_name for row_name in selected_rows if row_name not in eligible]
	if missing:
		frappe.throw(
			_("These schedule rows are no longer eligible: {0}").format(
				frappe.bold(", ".join(missing))
			)
		)

	from frappe.model.mapper import get_mapped_doc

	def condition(doc):
		return doc.name in selected_rows and doc.completion_status == "Pending"

	def update_status_and_detail(source, target, parent):
		target.maintenance_type = "Scheduled"

	def update_serial(source, target, parent):
		if source.item_reference:
			bundle = frappe.db.get_value(
				"Maintenance Schedule Item", source.item_reference, "serial_and_batch_bundle"
			)
			if bundle:
				serial_nos = frappe.get_doc("Serial and Batch Bundle", bundle).get_serial_nos()
				if len(serial_nos) == 1:
					target.serial_no = serial_nos[0]

	doclist = get_mapped_doc(
		"Maintenance Schedule",
		source_name,
		{
			"Maintenance Schedule": {
				"doctype": "Maintenance Visit",
				"field_map": {"name": "maintenance_schedule"},
				"validation": {"docstatus": ["=", 1]},
				"postprocess": update_status_and_detail,
			},
			"Maintenance Schedule Detail": {
				"doctype": "Maintenance Visit Purpose",
				"condition": condition,
				"field_map": {"sales_person": "service_person", "name": "maintenance_schedule_detail"},
				"postprocess": update_serial,
			},
		},
	)
	return doclist
