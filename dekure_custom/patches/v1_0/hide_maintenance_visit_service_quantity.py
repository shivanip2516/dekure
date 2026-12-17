"""Hide the retired Visit-only service quantity field without dropping its column."""

import frappe


def execute():
	field_name = frappe.db.get_value(
		"Custom Field",
		{"dt": "Maintenance Visit Purpose", "fieldname": "custom_service_quantity"},
		"name",
	)
	if not field_name:
		return

	frappe.db.set_value("Custom Field", field_name, "hidden", 1, update_modified=False)
	frappe.clear_cache(doctype="Maintenance Visit Purpose")
	frappe.db.updatedb("Maintenance Visit Purpose")
