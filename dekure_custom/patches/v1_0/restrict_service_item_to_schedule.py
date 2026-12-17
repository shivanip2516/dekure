"""Retire Service Item/Rate fields outside the Maintenance Schedule source row."""

import frappe


def _set_custom_field(fieldname, doctype, **values):
	name = frappe.db.get_value(
		"Custom Field", {"dt": doctype, "fieldname": fieldname}, "name"
	)
	if name:
		frappe.db.set_value("Custom Field", name, values, update_modified=False)


def execute():
	for doctype, fieldname in (
		("Sales Order Item", "custom_service_item"),
		("Sales Order Item", "custom_service_rate"),
		("Maintenance Schedule Detail", "custom_service_rate"),
		("Maintenance Visit Purpose", "custom_service_rate"),
		("Sales Invoice Item", "custom_service_item"),
		("Sales Invoice Item", "custom_service_rate"),
		("Sales Order Item", "custom_service_quantity"),
		("Maintenance Schedule Detail", "custom_service_quantity"),
		("Maintenance Visit Purpose", "custom_service_quantity"),
		("Sales Invoice Item", "custom_service_quantity"),
	):
		_set_custom_field(fieldname, doctype, hidden=1, read_only=1)

	_set_custom_field(
		"custom_service_item",
		"Maintenance Visit Purpose",
		hidden=0,
		read_only=1,
	)
	_set_custom_field(
		"custom_service_item",
		"Maintenance Schedule Detail",
		hidden=0,
		read_only=1,
	)
	_set_custom_field(
		"custom_service_item",
		"Maintenance Schedule Item",
		hidden=0,
		read_only=0,
	)
	for doctype in (
		"Sales Order Item",
		"Maintenance Schedule Detail",
		"Maintenance Visit Purpose",
		"Sales Invoice Item",
	):
		frappe.clear_cache(doctype=doctype)
