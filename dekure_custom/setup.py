import json

import frappe


REMARK_CONFIGS = {
	"Quotation": {"fieldname": "remark", "section": "custom_remarks_section"},
	"Sales Order": {"fieldname": "remark", "section": "custom_remarks_section"},
	"Sales Invoice": {"fieldname": "remarks", "section": "custom_remarks_section"},
	"Delivery Note": {"fieldname": "remark", "section": "custom_remarks_section"},
	"Purchase Order": {"fieldname": "remarks", "section": "custom_remarks_section"},
	"Purchase Invoice": {"fieldname": "remarks", "section": "custom_remarks_section"},
	"Purchase Receipt": {"fieldname": "remarks", "section": "custom_remarks_section"},
}

def _ensure_remarks_field(doctype, fieldname, section):
	meta = frappe.get_meta(doctype, cached=False)
	field = meta.get_field(fieldname)
	custom_field_name = frappe.db.get_value(
		"Custom Field", {"dt": doctype, "fieldname": fieldname}, "name"
	)

	if not field:
		custom_field_values = {
			"doctype": "Custom Field",
			"dt": doctype,
			"fieldname": fieldname,
			"fieldtype": "Text Editor",
			"label": "Remarks",
			"insert_after": section,
			"hidden": 0,
			"read_only": 0,
			"reqd": 0,
			"module": "Dekure Custom",
		}
		if custom_field_name:
			custom_field = frappe.get_doc("Custom Field", custom_field_name)
			custom_field.update(custom_field_values)
			custom_field.save(ignore_permissions=True)
		else:
			custom_field = frappe.get_doc(custom_field_values)
			custom_field.insert(ignore_permissions=True)

	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	make_property_setter(doctype, fieldname, "fieldtype", "Text Editor", "Data")
	make_property_setter(doctype, fieldname, "insert_after", section, "Data")
	frappe.clear_cache(doctype=doctype)
	frappe.db.updatedb(doctype)


def _merge_sales_invoice_remarks():
	"""Copy legacy custom remarks only when the retained standard field is empty."""
	if not frappe.get_meta("Sales Invoice", cached=False).get_field("remark"):
		return

	for row in frappe.get_all("Sales Invoice", fields=["name", "remark", "remarks"], limit_page_length=0):
		legacy = row.get("remark")
		current = row.get("remarks")
		if legacy and not current:
			frappe.db.set_value("Sales Invoice", row.name, "remarks", legacy, update_modified=False)
		elif legacy and current and legacy != current:
			frappe.logger("dekure_custom").warning(
				"Conflicting Sales Invoice remarks preserved: %s", row.name
			)


def _sync_remarks_field_orders():
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	fixture_path = frappe.get_app_path("dekure_custom", "fixtures", "property_setter.json")
	with open(fixture_path) as fixture_file:
		setters = json.load(fixture_file)

	for setter in setters:
		if (
			setter.get("property") == "field_order"
			and setter.get("doctype_or_field") == "DocType"
			and setter.get("doc_type") in REMARK_CONFIGS
		):
			make_property_setter(
				setter["doc_type"],
				None,
				"field_order",
				setter["value"],
				setter.get("property_type", "Data"),
				for_doctype=True,
			)


def ensure_remarks_customizations():
	"""Synchronize all existing Remarks fields without creating duplicates."""
	for doctype, config in REMARK_CONFIGS.items():
		_ensure_remarks_field(doctype, config["fieldname"], config["section"])

	_merge_sales_invoice_remarks()
	_sync_remarks_field_orders()

	# Sales Invoice keeps the standard ``remarks`` field for compatibility with
	# standard print formats; the legacy custom ``remark`` field is retained but hidden.
	meta = frappe.get_meta("Sales Invoice", cached=False)
	if meta.get_field("remark"):
		from frappe.custom.doctype.property_setter.property_setter import make_property_setter

		make_property_setter("Sales Invoice", "remark", "hidden", 1, "Check")
		frappe.clear_cache(doctype="Sales Invoice")


def ensure_purchase_order_remarks_field():
	"""Backward-compatible entry point for the existing PO migration patch."""
	_ensure_remarks_field("Purchase Order", "remarks", "custom_remarks_section")


def run_after_install():
	from dekure_custom.overrides.lead import ensure_prospect_status_option

	ensure_prospect_status_option()
	ensure_remarks_customizations()


def run_after_migrate():
	run_after_install()
