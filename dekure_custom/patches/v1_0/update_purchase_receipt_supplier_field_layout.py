import frappe


FIELD_LAYOUT = {
	"custom_supplier_invoice_no": "set_posting_time",
	"custom_supplier_invoice_date": "custom_supplier_invoice_no",
	"custom_supplier_eway_bill_no": "custom_supplier_invoice_date",
}


def execute():
	for fieldname, insert_after in FIELD_LAYOUT.items():
		custom_field_name = frappe.db.get_value(
			"Custom Field",
			{"dt": "Purchase Receipt", "fieldname": fieldname},
			"name",
		)
		if not custom_field_name:
			continue

		frappe.db.set_value(
			"Custom Field",
			custom_field_name,
			"insert_after",
			insert_after,
			update_modified=False,
		)

	frappe.clear_cache(doctype="Purchase Receipt")
