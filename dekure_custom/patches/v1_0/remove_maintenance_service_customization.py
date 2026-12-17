"""Remove only metadata created by the retired Maintenance service feature."""

import frappe


SERVICE_CUSTOM_FIELDS = {
	"Maintenance Schedule Item": ["custom_sales_order_item"],
	"Maintenance Schedule": ["custom_services"],
}


def _hide_visit_quantity_field():
	name = frappe.db.get_value(
		"Custom Field",
		{"dt": "Maintenance Visit Purpose", "fieldname": "custom_service_quantity"},
		"name",
	)
	if name:
		frappe.db.set_value("Custom Field", name, "hidden", 1, update_modified=False)


def execute():
	from frappe.custom.doctype.custom_field.custom_field import delete_custom_fields

	delete_custom_fields(SERVICE_CUSTOM_FIELDS)
	_hide_visit_quantity_field()
	for doctype in SERVICE_CUSTOM_FIELDS:
		frappe.clear_cache(doctype=doctype)
