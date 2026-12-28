"""Maintenance Schedule serial-number selector customization only."""

from __future__ import annotations

import frappe
from frappe import _
from frappe.model.mapper import get_mapped_doc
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
		from dekure_custom.serial_traceability import populate_schedule_item_serials
		for item in self.get("items") or []:
			if item.get("sales_order") and not item.get("serial_no"):
				populate_schedule_item_serials(item)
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


def _expand_serial_rows(schedule):
	from dekure_custom.serial_traceability import populate_schedule_item_serials

	for item in list(schedule.get("items") or []):
		# Mapped child rows can have no name until the parent is saved.  Generate
		# a stable local child-row identity now so Schedule Details can retain an
		# exact item_reference during the same unsaved workflow.
		if not item.name:
			item.name = frappe.generate_hash(length=10)
		if item.get("sales_order") and not item.get("custom_sales_order_item"):
			item.custom_sales_order_item = frappe.db.get_value(
				"Sales Order Item",
				{"parent": item.sales_order, "idx": item.idx, "item_code": item.item_code},
				"name",
			)
		serials, _ = populate_schedule_item_serials(item)
		if len(serials) <= 1:
			continue
		item.serial_no = serials[0]
		item.custom_serial_no = serials[0]
		for serial_no in serials[1:]:
			clone = schedule.append("items", {})
			if not clone.name:
				clone.name = frappe.generate_hash(length=10)
			for fieldname in (
				"item_code", "custom_service_item", "item_name", "description", "start_date",
				"end_date", "periodicity", "no_of_visits", "sales_person", "sales_order",
				"custom_sales_order_item", "custom_sales_invoice", "custom_sales_invoice_item",
			):
				clone.set(fieldname, item.get(fieldname))
			clone.serial_no = serial_no
			clone.custom_serial_no = serial_no


@frappe.whitelist()
def make_maintenance_schedule_from_sales_order(source_name, target_doc=None):
	from erpnext.selling.doctype.sales_order.sales_order import make_maintenance_schedule

	doclist = make_maintenance_schedule(source_name, target_doc)
	if not doclist:
		return doclist
	_expand_serial_rows(doclist)
	return doclist


@frappe.whitelist()
def make_maintenance_schedule_from_sales_invoice(source_name, target_doc=None):
	from dekure_custom.serial_traceability import resolve_sales_invoice_item

	source = frappe.get_doc("Sales Invoice", source_name)
	if source.docstatus != 1 or source.is_return:
		frappe.throw(_("Only a submitted normal Sales Invoice can create a Maintenance Schedule."))

	def select_item(row):
		serials, _ = resolve_sales_invoice_item(row)
		return bool(serials)

	def update_item(source_row, target_row, parent):
		serials, refs = resolve_sales_invoice_item(source_row)
		target_row.item_code = source_row.custom_maintained_item or source_row.item_code
		target_row.item_name = source_row.custom_maintained_item_name or source_row.item_name
		target_row.serial_no = ", ".join(serials)
		target_row.custom_serial_no = serials[0] if len(serials) == 1 else None
		target_row.custom_sales_invoice = source.name
		target_row.custom_sales_invoice_item = source_row.name
		target_row.custom_service_item = source_row.item_code if source_row.custom_maintained_item else None

	doclist = get_mapped_doc(
		"Sales Invoice",
		source_name,
		{
			"Sales Invoice": {"doctype": "Maintenance Schedule", "validation": {"docstatus": ["=", 1]}},
			"Sales Invoice Item": {
				"doctype": "Maintenance Schedule Item",
				"condition": select_item,
				"postprocess": update_item,
			},
		},
		target_doc,
	)
	_expand_serial_rows(doclist)
	return doclist


@frappe.whitelist()
def make_maintenance_visit_from_schedule(source_name, target_doc=None, item_name=None, s_id=None):
	"""Map a Schedule Detail serial into the standard Maintenance Visit row.

	ERPNext's mapper only reads ``serial_and_batch_bundle`` from the source
	item.  Our schedule rows intentionally store the resolved equipment serial
	in ``custom_serial_no``/``serial_no`` instead, so the standard mapper drops
	it.  Reuse the standard mapper, then fill the existing Visit fields from
	the exact mapped Schedule Detail reference.
	"""
	from erpnext.maintenance.doctype.maintenance_schedule.maintenance_schedule import (
		make_maintenance_visit,
	)

	doc = make_maintenance_visit(source_name, target_doc, item_name, s_id)
	schedule = frappe.get_doc("Maintenance Schedule", source_name)
	details = {row.name: row for row in schedule.get("schedules") or []}
	for purpose in doc.get("purposes") or []:
		source = details.get(purpose.get("maintenance_schedule_detail"))
		if not source:
			continue
		serial = source.get("custom_serial_no") or source.get("serial_no")
		if serial:
			purpose.serial_no = serial
			if "\n" not in serial:
				purpose.custom_maintained_serial_no = serial
		purpose.custom_maintained_item = source.get("item_code")
		purpose.custom_maintained_item_name = source.get("item_name")
		if source.get("custom_service_item"):
			purpose.custom_service_item = source.custom_service_item
	return doc
