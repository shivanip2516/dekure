"""Service-item fields shared by Maintenance sales documents."""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import cint


SERVICE_ITEM_GROUP = "Services"

SERVICE_FIELD_CONFIGS = {
	"Maintenance Schedule Item": [
		{
			"fieldname": "custom_service_item",
			"fieldtype": "Link",
			"label": "Service Item",
			"options": "Item",
			"insert_after": "item_code",
			"module": "Dekure Custom",
		},
		{
			"fieldname": "custom_sales_order_item",
			"fieldtype": "Link",
			"label": "Sales Order Item",
			"options": "Sales Order Item",
			"insert_after": "sales_order",
			"hidden": 1,
			"read_only": 1,
			"module": "Dekure Custom",
		},
		{
			"fieldname": "custom_sales_invoice",
			"fieldtype": "Link",
			"label": "Sales Invoice",
			"options": "Sales Invoice",
			"insert_after": "custom_sales_order_item",
			"hidden": 1,
			"read_only": 1,
			"module": "Dekure Custom",
		},
		{
			"fieldname": "custom_sales_invoice_item",
			"fieldtype": "Link",
			"label": "Sales Invoice Item",
			"options": "Sales Invoice Item",
			"insert_after": "custom_sales_invoice",
			"hidden": 1,
			"read_only": 1,
			"module": "Dekure Custom",
		},
	],
	"Maintenance Schedule Detail": [
		{
			"fieldname": "custom_service_item",
			"fieldtype": "Link",
			"label": "Service Item",
			"options": "Item",
			"insert_after": "item_code",
			"read_only": 1,
			"module": "Dekure Custom",
		},
		{
			"fieldname": "custom_serial_no",
			"fieldtype": "Link",
			"label": "Serial No",
			"options": "Serial No",
			"insert_after": "serial_no",
			"reqd": 0,
			"read_only": 0,
			"module": "Dekure Custom",
		},
		{
			"fieldname": "custom_return_status",
			"fieldtype": "Select",
			"label": "Maintenance Status",
			"options": "Active\nReturned",
			"default": "Active",
			"insert_after": "completion_status",
			"module": "Dekure Custom",
		},
		{
			"fieldname": "custom_sales_order_item",
			"fieldtype": "Link",
			"label": "Sales Order Item",
			"options": "Sales Order Item",
			"insert_after": "item_reference",
			"hidden": 1,
			"read_only": 1,
			"module": "Dekure Custom",
		},
		{
			"fieldname": "custom_source_sales_invoice_item",
			"fieldtype": "Link",
			"label": "Sales Invoice Item",
			"options": "Sales Invoice Item",
			"insert_after": "custom_source_sales_invoice",
			"hidden": 1,
			"read_only": 1,
			"module": "Dekure Custom",
		},
		{
			"fieldname": "custom_remarks",
			"fieldtype": "Small Text",
			"label": "Remarks",
			"insert_after": "custom_source_sales_invoice_item",
			"reqd": 0,
			"hidden": 0,
			"read_only": 0,
			"allow_on_submit": 1,
			"in_list_view": 1,
			"default": "",
			"module": "Dekure Custom",
		},
	],
	"Maintenance Visit Purpose": [
		{
			"fieldname": "custom_service_item",
			"fieldtype": "Link",
			"label": "Service Item",
			"options": "Item",
			"insert_after": "item_code",
			"read_only": 1,
			"module": "Dekure Custom",
		},
		{
			"fieldname": "custom_maintained_item",
			"fieldtype": "Link",
			"label": "Maintained Item",
			"options": "Item",
			"insert_after": "custom_service_item",
			"read_only": 1,
			"module": "Dekure Custom",
		},
		{
			"fieldname": "custom_maintained_item_name",
			"fieldtype": "Data",
			"label": "Maintained Item Name",
			"insert_after": "custom_maintained_item",
			"read_only": 1,
			"module": "Dekure Custom",
		},
		{
			"fieldname": "custom_maintained_serial_no",
			"fieldtype": "Link",
			"label": "Maintained Serial No",
			"options": "Serial No",
			"insert_after": "custom_maintained_item_name",
			"read_only": 1,
			"module": "Dekure Custom",
		},
		{
			"fieldname": "custom_is_chargeable",
			"fieldtype": "Check",
			"label": "Chargeable",
			"default": 1,
			"insert_after": "custom_maintained_serial_no",
			"module": "Dekure Custom",
		},
		{
			"fieldname": "custom_schedule_service",
			"fieldtype": "Data",
			"label": "Schedule Service",
			"insert_after": "maintenance_schedule_detail",
			"hidden": 1,
			"read_only": 1,
			"module": "Dekure Custom",
		},
		{
			"fieldname": "custom_sales_order",
			"fieldtype": "Link",
			"label": "Sales Order",
			"options": "Sales Order",
			"insert_after": "custom_schedule_service",
			"hidden": 1,
			"read_only": 1,
			"module": "Dekure Custom",
		},
		{
			"fieldname": "custom_sales_order_item",
			"fieldtype": "Data",
			"label": "Sales Order Item",
			"insert_after": "custom_sales_order",
			"hidden": 1,
			"read_only": 1,
			"module": "Dekure Custom",
		},
		{
			"fieldname": "custom_source_sales_invoice",
			"fieldtype": "Link",
			"label": "Source Sales Invoice",
			"options": "Sales Invoice",
			"insert_after": "custom_sales_order_item",
			"hidden": 1,
			"read_only": 1,
			"module": "Dekure Custom",
		},
		{
			"fieldname": "custom_source_sales_invoice_item",
			"fieldtype": "Link",
			"label": "Source Sales Invoice Item",
			"options": "Sales Invoice Item",
			"insert_after": "custom_source_sales_invoice",
			"hidden": 1,
			"read_only": 1,
			"module": "Dekure Custom",
		},
	],
	"Sales Invoice Item": [
		{
			"fieldname": "custom_delivered_serial_nos",
			"fieldtype": "Small Text",
			"label": "Delivered Serial Numbers",
			"insert_after": "serial_no",
			"in_list_view": 1,
			"columns": 2,
			"read_only": 1,
			"module": "Dekure Custom",
		},
		{
			"fieldname": "custom_maintained_item",
			"fieldtype": "Link",
			"label": "Maintained Item",
			"options": "Item",
			"insert_after": "item_code",
			"module": "Dekure Custom",
		},
		{
			"fieldname": "custom_maintained_item_name",
			"fieldtype": "Data",
			"label": "Maintained Item Name",
			"insert_after": "custom_maintained_item",
			"module": "Dekure Custom",
		},
		{
			"fieldname": "custom_maintained_serial_no",
			"fieldtype": "Link",
			"label": "Maintained Serial No",
			"options": "Serial No",
			"insert_after": "custom_maintained_item_name",
			"module": "Dekure Custom",
		},
		{
			"fieldname": "custom_maintenance_visit",
			"fieldtype": "Link",
			"label": "Maintenance Visit",
			"options": "Maintenance Visit",
			"insert_after": "custom_maintained_serial_no",
			"hidden": 1,
			"read_only": 1,
			"module": "Dekure Custom",
		},
		{
			"fieldname": "custom_maintenance_schedule",
			"fieldtype": "Link",
			"label": "Maintenance Schedule",
			"options": "Maintenance Schedule",
			"insert_after": "custom_maintenance_visit",
			"hidden": 1,
			"read_only": 1,
			"module": "Dekure Custom",
		},
		{
			"fieldname": "custom_maintenance_schedule_detail",
			"fieldtype": "Data",
			"label": "Maintenance Schedule Detail",
			"insert_after": "custom_maintenance_schedule",
			"hidden": 1,
			"read_only": 1,
			"module": "Dekure Custom",
		},
		{
			"fieldname": "custom_sales_order",
			"fieldtype": "Link",
			"label": "Sales Order",
			"options": "Sales Order",
			"insert_after": "custom_maintenance_schedule_detail",
			"hidden": 1,
			"read_only": 1,
			"module": "Dekure Custom",
		},
		{
			"fieldname": "custom_sales_order_item",
			"fieldtype": "Data",
			"label": "Sales Order Item",
			"insert_after": "custom_sales_order",
			"hidden": 1,
			"read_only": 1,
			"module": "Dekure Custom",
		},
		{
			"fieldname": "custom_maintenance_visit_purpose",
			"fieldtype": "Data",
			"label": "Maintenance Visit Purpose",
			"insert_after": "custom_sales_order_item",
			"hidden": 1,
			"read_only": 1,
			"module": "Dekure Custom",
		},
	],
	"Delivery Note Item": [
		{
			"fieldname": "custom_source_credit_note", "fieldtype": "Link", "label": "Source Credit Note",
			"options": "Sales Invoice", "insert_after": "si_detail", "hidden": 1, "read_only": 1,
			"module": "Dekure Custom",
		},
		{
			"fieldname": "custom_return_delivery_note", "fieldtype": "Link", "label": "Return Delivery Note",
			"options": "Delivery Note", "insert_after": "custom_source_credit_note", "hidden": 1, "read_only": 1,
			"module": "Dekure Custom",
		},
		{
			"fieldname": "custom_original_sales_invoice", "fieldtype": "Link", "label": "Original Sales Invoice",
			"options": "Sales Invoice", "insert_after": "custom_return_delivery_note", "hidden": 1, "read_only": 1,
			"module": "Dekure Custom",
		},
		{
			"fieldname": "custom_returned_serial_no", "fieldtype": "Link", "label": "Returned Serial No",
			"options": "Serial No", "insert_after": "custom_original_sales_invoice", "hidden": 1, "read_only": 1,
			"module": "Dekure Custom",
		},
	],
	"Sales Invoice": [
		{
			"fieldname": "custom_replacement_against",
			"fieldtype": "Link",
			"label": "Replacement Against",
			"options": "Sales Invoice",
			"insert_after": "return_against",
			"module": "Dekure Custom",
		},
	],
}

TEXT_PROPERTIES = {"fieldname", "label", "options", "default", "description", "insert_after"}


def _normalise_field(definition):
	definition = definition.copy()
	for key in TEXT_PROPERTIES:
		if key in definition and definition[key] is not None and not isinstance(definition[key], str):
			definition[key] = str(definition[key])
	return definition


def ensure_service_item_fields():
	"""Create or update only changed service fields; never resave unchanged metadata."""
	from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

	for doctype, definitions in SERVICE_FIELD_CONFIGS.items():
		for raw_definition in definitions:
			definition = _normalise_field(raw_definition)
			matches = frappe.get_all(
				"Custom Field",
				filters={"dt": doctype, "fieldname": definition["fieldname"]},
				pluck="name",
				limit_page_length=0,
			)
			if len(matches) > 1:
				frappe.throw(
					_("Duplicate Custom Fields found for {0}.{1}: {2}").format(
						doctype, definition["fieldname"], ", ".join(matches)
					)
				)
			if not matches:
				create_custom_fields({doctype: [definition]}, ignore_validate=True, update=False)
				continue

			field = frappe.get_doc("Custom Field", matches[0])
			changes = {
				key: value for key, value in definition.items() if field.get(key) != value
			}
			if changes:
				field.update(changes)
				field.flags.ignore_validate = True
				field.save(ignore_permissions=True, ignore_version=True)

		frappe.clear_cache(doctype=doctype)
		frappe.db.updatedb(doctype)


def ensure_maintenance_lifecycle_properties():
	"""Allow only lifecycle-controlled child fields to change after submission."""
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	for doctype, fieldname in (
		("Maintenance Schedule Detail", "custom_return_status"),
		("Maintenance Schedule Detail", "custom_remarks"),
		("Maintenance Schedule Detail", "serial_no"),
		("Maintenance Schedule Detail", "custom_serial_no"),
		("Maintenance Schedule Item", "serial_no"),
		("Maintenance Schedule Item", "custom_serial_no"),
	):
		if frappe.get_meta(doctype, cached=False).get_field(fieldname):
			make_property_setter(doctype, fieldname, "allow_on_submit", 1, "Check")
		frappe.clear_cache(doctype=doctype)


@frappe.whitelist()
def service_item_query(doctype, txt, searchfield, start, page_len, filters=None):
	"""Backward-compatible Link query for deployed Maintenance Schedule scripts."""
	if doctype != "Item":
		return []

	requested_filters = frappe.parse_json(filters or "{}") if isinstance(filters, str) else (filters or {})
	if requested_filters.get("item_group") not in (None, SERVICE_ITEM_GROUP):
		return []

	text = (txt or "").strip()
	return frappe.get_list(
		"Item",
		filters={
			"item_group": SERVICE_ITEM_GROUP,
		},
		or_filters=(
			[
				["name", "like", f"%{text}%"],
				["item_name", "like", f"%{text}%"],
			]
			if text
			else None
		),
		fields=["name", "item_name"],
		order_by="name asc",
		limit_start=int(start or 0),
		limit_page_length=int(page_len or 20),
		as_list=True,
	)


def _copy_if_empty(target, source, fieldname):
	if target.get(fieldname) in (None, "") and source.get(fieldname) not in (None, ""):
		target.set(fieldname, source.get(fieldname))


def copy_schedule_service_items(doc):
	"""Copy the user-selected service from Schedule Item to generated details."""
	items_by_name = {item.name: item for item in doc.get("items") or []}
	for detail in doc.get("schedules") or []:
		source = items_by_name.get(detail.get("item_reference"))
		if source:
			detail.custom_service_item = source.get("custom_service_item")
			detail.custom_return_status = detail.get("custom_return_status") or "Active"
			detail.serial_no = source.get("serial_no")
			detail.custom_serial_no = source.get("custom_serial_no")
			detail.custom_sales_order_item = source.get("custom_sales_order_item")
			if source.get("custom_sales_invoice"):
				detail.custom_source_sales_invoice = source.get("custom_sales_invoice")
			if source.get("custom_sales_invoice_item"):
				detail.custom_source_sales_invoice_item = source.get("custom_sales_invoice_item")


def _validate_service_row(row, parent=None):
	service_item = row.get("custom_service_item")
	if not service_item:
		return

	fields = ["name", "item_group", "disabled", "is_stock_item"]
	values = frappe.db.get_value("Item", service_item, fields)
	item = frappe._dict(zip(fields, values)) if values else None
	if not item:
		frappe.throw(_("Service Item {0} does not exist.").format(frappe.bold(service_item)))
	if item.item_group != SERVICE_ITEM_GROUP:
		frappe.throw(
			_("Service Item {0} must belong to the {1} Item Group.").format(
				frappe.bold(service_item), frappe.bold(SERVICE_ITEM_GROUP)
			)
		)
	if item.disabled or item.is_stock_item:
		frappe.throw(_("Service Item {0} must be enabled and non-stock.").format(frappe.bold(service_item)))
	if parent and parent.doctype == "Maintenance Schedule" and not row.get("item_reference"):
		frappe.throw(_("A Maintenance Schedule Detail with a Service Item must reference its maintained item row."))
	if parent and parent.doctype == "Maintenance Visit" and parent.get("maintenance_schedule"):
		detail = row.get("maintenance_schedule_detail")
		if not detail or not frappe.db.exists(
			"Maintenance Schedule Detail",
			{
				"name": detail,
				"parent": parent.maintenance_schedule,
				"parenttype": "Maintenance Schedule",
				"parentfield": "schedules",
			},
		):
			frappe.throw(_("Service row must reference a detail from the selected Maintenance Schedule."))
		maintained_item = row.get("custom_maintained_item")
		serial_no = row.get("custom_maintained_serial_no")
		if maintained_item and serial_no:
			serial_item = frappe.db.get_value("Serial No", serial_no, "item_code")
			if serial_item != maintained_item:
				frappe.throw(_("Maintained Serial No does not belong to the Maintained Item."))


def _sales_order_item_for_schedule_detail(row):
	if not row.item_reference:
		return None
	fields = ["sales_order", "item_code", "idx"]
	values = frappe.db.get_value("Maintenance Schedule Item", row.item_reference, fields)
	return frappe._dict(zip(fields, values)) if values else None


def _sales_order_item_for_schedule_item(schedule_item):
	if not schedule_item or not schedule_item.sales_order:
		return None
	fields = ["name", "idx"]
	rows = frappe.get_all(
		"Sales Order Item",
		filters={"parent": schedule_item.sales_order, "item_code": schedule_item.item_code},
		fields=fields,
		order_by="idx asc",
		limit_page_length=0,
		as_list=True,
	)
	rows = [frappe._dict(zip(fields, values)) for values in rows]
	return next((row for row in rows if row.idx == schedule_item.idx), None) or (
		rows[0] if len(rows) == 1 else None
	)


def _copy_visit_service_from_schedule(doc):
	if not doc.get("maintenance_schedule"):
		return
	for purpose in doc.get("purposes") or []:
		if not purpose.get("maintenance_schedule_detail"):
			continue
		fields = ["name", "item_code", "item_name", "serial_no", "item_reference"]
		# custom_serial_no was introduced after the standard field.  Older sites
		# may not have its column until the app migration has run, so never put a
		# missing custom field in the SQL SELECT.
		optional_fields = [
			"custom_service_item",
			"custom_serial_no",
			"custom_sales_order_item",
			"custom_source_sales_invoice",
			"custom_source_sales_invoice_item",
		]
		meta = frappe.get_meta("Maintenance Schedule Detail", cached=False)
		for fieldname in optional_fields:
			if meta.has_field(fieldname) and frappe.db.has_column("Maintenance Schedule Detail", fieldname):
				fields.append(fieldname)
		values = frappe.db.get_value(
			"Maintenance Schedule Detail",
			{
				"name": purpose.maintenance_schedule_detail,
				"parent": doc.maintenance_schedule,
				"parenttype": "Maintenance Schedule",
				"parentfield": "schedules",
			},
			fields,
		)
		source = frappe._dict(zip(fields, values)) if values else None
		if source:
			_copy_if_empty(purpose, source, "custom_service_item")
			if not purpose.get("custom_maintained_item"):
				purpose.set("custom_maintained_item", source.item_code)
			if not purpose.get("custom_maintained_item_name"):
				purpose.set("custom_maintained_item_name", source.item_name)
			if not purpose.get("custom_maintained_serial_no"):
				serial = source.get("custom_serial_no") or source.get("serial_no")
				if serial and "\n" not in serial:
					purpose.set("custom_maintained_serial_no", serial)
			if source.get("custom_sales_order_item"):
				purpose.set("custom_sales_order_item", source.get("custom_sales_order_item"))
			if source.get("custom_source_sales_invoice"):
				purpose.set("custom_source_sales_invoice", source.get("custom_source_sales_invoice"))
			if source.get("custom_source_sales_invoice_item"):
				purpose.set("custom_source_sales_invoice_item", source.get("custom_source_sales_invoice_item"))
			if not purpose.get("custom_schedule_service"):
				purpose.set("custom_schedule_service", source.name)
			schedule_item = _sales_order_item_for_schedule_detail(source)
			if schedule_item:
				purpose.set("custom_sales_order", schedule_item.sales_order)
				sales_order_item = _sales_order_item_for_schedule_item(schedule_item)
				if sales_order_item:
					purpose.set("custom_sales_order_item", sales_order_item.name)


def validate_service_fields(doc, method=None):
	if doc.doctype == "Maintenance Schedule":
		copy_schedule_service_items(doc)
		for item in doc.get("items") or []:
			_validate_service_row(item)
	elif doc.doctype == "Maintenance Visit":
		_copy_visit_service_from_schedule(doc)
	else:
		return
	rows = doc.get("schedules") if doc.doctype == "Maintenance Schedule" else doc.get("purposes")

	for row in rows or []:
		_validate_service_row(row, doc)


def _submitted_schedule(source_name):
	frappe.has_permission("Maintenance Schedule", "read", source_name, throw=True)
	schedule = frappe.get_doc("Maintenance Schedule", source_name)
	if schedule.docstatus != 1:
		frappe.throw(_("Only submitted Maintenance Schedules can create visits."))
	return schedule


def _eligible_schedule_rows(schedule):
	item_rows = {item.name: item for item in schedule.items}
	return [
		row
		for row in schedule.schedules
		if row.completion_status == "Pending"
		and row.item_reference in item_rows
		and (not row.item_code or row.item_code == item_rows[row.item_reference].item_code)
	]


@frappe.whitelist()
def get_pending_visit_rows(source_name):
	schedule = _submitted_schedule(source_name)
	return [
		{
			"id": row.name,
			"detail_reference": row.name,
			"item_name": row.item_name,
			"service_item": _display_service_items(row.custom_service_item),
			"serial_no": row.serial_no,
			"scheduled_date": row.scheduled_date,
			"status": row.get("custom_return_status") or "Active",
		}
		for row in _eligible_schedule_rows(schedule)
	]


def _display_service_items(value):
	"""Format one or more configured service values for the popup only."""
	if not value:
		return ""
	if isinstance(value, (list, tuple, set)):
		values = value
	else:
		values = str(value).replace("\n", ",").split(",")
	return ", ".join(dict.fromkeys(item.strip() for item in values if item and item.strip()))


@frappe.whitelist()
def make_maintenance_visit_multiple(source_name, selected_rows):
	"""Use ERPNext's standard mapping for selected schedule detail rows."""
	schedule = _submitted_schedule(source_name)
	selected_rows = list(dict.fromkeys(frappe.parse_json(selected_rows or "[]")))
	if not selected_rows:
		frappe.throw(_("Select at least one scheduled item."))

	eligible = {row.name: row for row in _eligible_schedule_rows(schedule)}
	missing = [name for name in selected_rows if name not in eligible]
	if missing:
		frappe.throw(_("These schedule rows are no longer eligible: {0}").format(", ".join(missing)))
	returned = [row.name for row in eligible.values() if row.name in selected_rows and (row.get("custom_return_status") or "Active") == "Returned"]
	if returned:
		frappe.throw(_("Returned items cannot be scheduled for a new Maintenance Visit."))

	from frappe.model.mapper import get_mapped_doc

	def condition(row):
		return row.name in selected_rows and row.completion_status == "Pending"

	def update_visit(source, target, parent):
		target.maintenance_type = "Scheduled"

	def update_purpose(source, target, parent):
		_target_service_fields(source, target, schedule.name)
		if source.item_reference:
			bundle = frappe.db.get_value(
				"Maintenance Schedule Item", source.item_reference, "serial_and_batch_bundle"
			)
			if bundle:
				serial_nos = frappe.get_doc("Serial and Batch Bundle", bundle).get_serial_nos()
				if len(serial_nos) == 1:
					target.serial_no = serial_nos[0]

	return get_mapped_doc(
		"Maintenance Schedule",
		source_name,
		{
			"Maintenance Schedule": {
				"doctype": "Maintenance Visit",
				"field_map": {"name": "maintenance_schedule"},
				"validation": {"docstatus": ["=", 1]},
				"postprocess": update_visit,
			},
			"Maintenance Schedule Detail": {
				"doctype": "Maintenance Visit Purpose",
				"condition": condition,
				"field_map": {"sales_person": "service_person", "name": "maintenance_schedule_detail"},
				"postprocess": update_purpose,
			},
		},
	)


def _target_service_fields(source, target, schedule_name):
	if source.custom_service_item:
		target.custom_service_item = source.custom_service_item
	target.custom_maintained_item = source.item_code
	target.custom_maintained_item_name = source.item_name
	if source.serial_no and "\n" not in source.serial_no:
		target.custom_maintained_serial_no = source.serial_no
	target.custom_schedule_service = source.name
	target.custom_sales_order = None
	target.custom_sales_order_item = None
	schedule_item = _sales_order_item_for_schedule_detail(source)
	if schedule_item:
		target.custom_sales_order = schedule_item.sales_order
		sales_order_item = _sales_order_item_for_schedule_item(schedule_item)
		if sales_order_item:
			target.custom_sales_order_item = sales_order_item.name


def _service_description(purpose):
	service_label = purpose.custom_service_item or purpose.item_code
	description = purpose.description or f"Service: {service_label}"
	references = [f"For Item: {purpose.custom_maintained_item or purpose.item_code}"]
	if purpose.custom_maintained_serial_no:
		references.append(f"Serial No: {purpose.custom_maintained_serial_no}")
	return f"{description}\n\n" + "\n".join(references)


@frappe.whitelist()
def make_sales_invoice_from_visit(source_name):
	frappe.has_permission("Maintenance Visit", "read", source_name, throw=True)
	frappe.has_permission("Sales Invoice", "create", throw=True)
	visit = frappe.get_doc("Maintenance Visit", source_name)
	service_rows = []
	for row in visit.purposes:
		chargeable = row.get("custom_is_chargeable")
		if row.custom_service_item and cint(1 if chargeable in (None, "") else chargeable) == 1:
			service_rows.append(row)
	if not service_rows:
		frappe.throw(_("No chargeable service items are available for Sales Invoice creation."))

	purpose_names = [row.name for row in service_rows]
	existing_rows = frappe.get_all(
		"Sales Invoice Item",
		filters={
			"custom_maintenance_visit": source_name,
			"custom_maintenance_visit_purpose": ["in", purpose_names],
		},
		fields=["custom_maintenance_visit_purpose"],
		as_list=True,
		limit_page_length=0,
	)
	invoiced_purposes = {row[0] for row in existing_rows}
	remaining = [row for row in service_rows if row.name not in invoiced_purposes]
	if not remaining:
		frappe.throw(_("All service rows in this Maintenance Visit have already been invoiced."))
	from frappe.model.mapper import get_mapped_doc

	def condition(row):
		return row.name in {item.name for item in remaining}

	def update_invoice(source, target, parent):
		target.qty = 1
		target.item_code = source.custom_service_item
		target.description = _service_description(source)
		target.custom_maintained_item = source.custom_maintained_item
		target.custom_maintained_item_name = source.custom_maintained_item_name
		target.custom_maintained_serial_no = source.custom_maintained_serial_no
		target.custom_maintenance_visit = visit.name
		target.custom_maintenance_schedule = visit.maintenance_schedule
		target.custom_maintenance_schedule_detail = source.maintenance_schedule_detail
		target.custom_sales_order = source.custom_sales_order
		target.custom_sales_order_item = source.custom_sales_order_item
		target.custom_maintenance_visit_purpose = source.name

	def set_missing_values(source, target):
		target.run_method("set_missing_values")
		for item in target.items:
			if item.custom_maintenance_visit_purpose:
				purpose = next(
					(row for row in remaining if row.name == item.custom_maintenance_visit_purpose), None
				)
				if purpose:
					item.qty = 1
		target.run_method("calculate_taxes_and_totals")

	return get_mapped_doc(
		"Maintenance Visit",
		visit.name,
		{
			"Maintenance Visit": {
				"doctype": "Sales Invoice",
			},
			"Maintenance Visit Purpose": {
				"doctype": "Sales Invoice Item",
				"condition": condition,
				"postprocess": update_invoice,
			},
		},
		postprocess=set_missing_values,
	)
