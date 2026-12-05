import frappe


CUSTOM_FIELDS = (
	{
		"name": "Purchase Receipt-custom_supplier_delivery_note_date",
		"dt": "Purchase Receipt",
		"fieldname": "custom_supplier_delivery_note_date",
		"fieldtype": "Date",
		"label": "Supplier Delivery Note Date",
		"insert_after": "supplier_delivery_note",
		"reqd": 0,
		"read_only": 0,
		"module": "Dekure Custom",
	},
	{
		"name": "Purchase Receipt-custom_supplier_invoice_no",
		"dt": "Purchase Receipt",
		"fieldname": "custom_supplier_invoice_no",
		"fieldtype": "Data",
		"label": "Supplier Invoice No.",
		"insert_after": "set_posting_time",
		"reqd": 0,
		"read_only": 0,
		"module": "Dekure Custom",
	},
	{
		"name": "Purchase Receipt-custom_supplier_invoice_date",
		"dt": "Purchase Receipt",
		"fieldname": "custom_supplier_invoice_date",
		"fieldtype": "Date",
		"label": "Supplier Invoice Date",
		"insert_after": "custom_supplier_invoice_no",
		"reqd": 0,
		"read_only": 0,
		"module": "Dekure Custom",
	},
	{
		"name": "Purchase Receipt-custom_supplier_eway_bill_no",
		"dt": "Purchase Receipt",
		"fieldname": "custom_supplier_eway_bill_no",
		"fieldtype": "Data",
		"label": "Supplier E-way Bill No.",
		"insert_after": "custom_supplier_invoice_date",
		"reqd": 0,
		"read_only": 0,
		"module": "Dekure Custom",
	},
)


def execute():
	for custom_field in CUSTOM_FIELDS:
		existing_name = frappe.db.exists("Custom Field", custom_field["name"])
		if not existing_name:
			existing_name = frappe.db.exists(
				"Custom Field",
				{
					"dt": custom_field["dt"],
					"fieldname": custom_field["fieldname"],
				},
			)

		if existing_name:
			frappe.db.set_value(
				"Custom Field",
				existing_name,
				{key: value for key, value in custom_field.items() if key != "name"},
				update_modified=False,
			)
		else:
			frappe.get_doc({"doctype": "Custom Field", **custom_field}).insert(
				ignore_permissions=True
			)

	frappe.clear_cache(doctype="Purchase Receipt")
