import frappe


PURCHASE_ORDER_REMARKS = {
	"doctype": "Custom Field",
	"dt": "Purchase Order",
	"fieldname": "remarks",
	"fieldtype": "Text Editor",
	"label": "Remarks",
	"insert_after": "custom_remarks_section",
	"hidden": 0,
	"read_only": 0,
	"reqd": 0,
	"module": "Dekure Custom",
}


def ensure_purchase_order_remarks_field():
	"""Ensure PO remarks metadata and schema exist without duplicating standard fields."""
	doctype = "Purchase Order"
	meta = frappe.get_meta(doctype, cached=False)
	field = meta.get_field("remarks")
	custom_field_name = frappe.db.get_value(
		"Custom Field", {"dt": doctype, "fieldname": "remarks"}, "name"
	)

	if not field:
		if custom_field_name:
			custom_field = frappe.get_doc("Custom Field", custom_field_name)
			custom_field.update(PURCHASE_ORDER_REMARKS)
			custom_field.save(ignore_permissions=True)
		else:
			custom_field = frappe.get_doc(PURCHASE_ORDER_REMARKS)
			custom_field.insert(ignore_permissions=True)

	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	make_property_setter(doctype, "remarks", "fieldtype", "Text Editor", "Data")
	make_property_setter(doctype, "remarks", "insert_after", "custom_remarks_section", "Data")
	frappe.clear_cache(doctype=doctype)
	frappe.db.updatedb(doctype)


def run_after_install():
	from dekure_custom.overrides.lead import ensure_prospect_status_option

	ensure_prospect_status_option()
	ensure_purchase_order_remarks_field()


def run_after_migrate():
	run_after_install()
