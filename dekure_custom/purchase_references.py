"""Purchase Order and Purchase Receipt references for buying documents.

The values are print/display references only.  They do not replace ERPNext's
standard item links and do not affect stock or accounting calculations.
"""

from __future__ import annotations

import json

import frappe
from frappe.utils import formatdate, getdate


REFERENCE_FIELDS = {
	"Purchase Receipt": {
		"po_number": "custom_po_number",
		"po_date": "custom_po_date",
		"po_manual": "custom_po_reference_manual",
	},
	"Purchase Invoice": {
		"po_number": "custom_po_number",
		"po_date": "custom_po_date",
		"pr_number": "custom_purchase_receipt_number",
		"pr_date": "custom_purchase_receipt_date",
		"po_manual": "custom_po_reference_manual",
		"pr_manual": "custom_purchase_receipt_reference_manual",
	},
}


def _field_configs():
	return {
		"Purchase Receipt": [
			{
				"fieldname": "custom_po_number",
				"fieldtype": "Data",
				"label": "PO Number",
				"insert_after": "supplier",
			},
			{
				"fieldname": "custom_po_date",
				"fieldtype": "Date",
				"label": "PO Date",
				"insert_after": "custom_po_number",
			},
			{
				"fieldname": "custom_po_reference_manual",
				"fieldtype": "Check",
				"label": "PO Reference Manually Edited",
				"hidden": 1,
				"read_only": 1,
				"default": "0",
			},
		],
		"Purchase Invoice": [
			{
				"fieldname": "custom_po_number",
				"fieldtype": "Data",
				"label": "PO Number",
				"insert_after": "supplier",
			},
			{
				"fieldname": "custom_po_date",
				"fieldtype": "Date",
				"label": "PO Date",
				"insert_after": "custom_po_number",
			},
			{
				"fieldname": "custom_purchase_receipt_number",
				"fieldtype": "Data",
				"label": "Purchase Receipt Number",
				"insert_after": "custom_po_date",
			},
			{
				"fieldname": "custom_purchase_receipt_date",
				"fieldtype": "Date",
				"label": "Purchase Receipt Date",
				"insert_after": "custom_purchase_receipt_number",
			},
			{
				"fieldname": "custom_po_reference_manual",
				"fieldtype": "Check",
				"label": "PO Reference Manually Edited",
				"hidden": 1,
				"read_only": 1,
				"default": "0",
			},
			{
				"fieldname": "custom_purchase_receipt_reference_manual",
				"fieldtype": "Check",
				"label": "Purchase Receipt Reference Manually Edited",
				"hidden": 1,
				"read_only": 1,
				"default": "0",
			},
		],
	}


def ensure_purchase_reference_fields():
	"""Create/update only this app's reference fields; safe to run repeatedly."""
	from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

	blocked = _convert_existing_reference_values()
	field_configs = _field_configs()
	for doctype, fieldname in blocked:
		for field in field_configs[doctype]:
			if field["fieldname"] == fieldname:
				field["fieldtype"] = "Small Text"
	create_custom_fields(
		field_configs,
		ignore_validate=True,
		update=True,
	)
	_sync_field_orders()
	for doctype in REFERENCE_FIELDS:
		frappe.clear_cache(doctype=doctype)
		frappe.db.updatedb(doctype)


def _convert_existing_reference_values():
	"""Normalize safe legacy values before a Small Text -> Data/Date change.

	A scalar Date field cannot represent multiple dates. Such rows are reported
	and left untouched so a migration never silently truncates their value.
	"""
	blocked = set()
	for doctype, fields in _field_configs().items():
		for field in fields:
			if field["fieldtype"] != "Date":
				continue
			custom_field = frappe.db.get_value(
				"Custom Field",
				{"dt": doctype, "fieldname": field["fieldname"]},
				["name", "fieldtype"],
				as_dict=True,
			)
			if not custom_field or custom_field.fieldtype == "Date":
				continue
			unsafe = []
			for row in frappe.get_all(doctype, fields=["name", field["fieldname"]], limit_page_length=0):
				value = row.get(field["fieldname"])
				if not value:
					continue
				try:
					if "," in str(value) or "\n" in str(value):
						raise ValueError
					parsed = getdate(value)
					frappe.db.set_value(doctype, row.name, field["fieldname"], parsed, update_modified=False)
				except (TypeError, ValueError):
					unsafe.append(row.name)
			if unsafe:
				blocked.add((doctype, field["fieldname"]))
				frappe.logger("dekure_custom").warning(
					"Skipped %s conversion for %s rows with non-scalar dates: %s",
					field["fieldname"],
					doctype,
					", ".join(unsafe[:20]),
				)
	return {
		(doctype, fieldname)
		for doctype, fieldname in blocked
	}


def _sync_field_orders():
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	sequences = {
		"Purchase Invoice": {
			"breaks": ["column_break_6", "column_break1"],
			"left": ["naming_series", "supplier", "custom_po_number", "custom_po_date", "custom_purchase_receipt_number", "custom_purchase_receipt_date", "supplier_name", "ewaybill", "tax_id", "company"],
			"middle": ["posting_date", "posting_time", "set_posting_time", "due_date", "custom_print_bank_account"],
			"right": ["is_paid", "is_return", "is_reverse_charge", "is_boe_applicable", "apply_tds"],
		},
		"Purchase Receipt": {
			"breaks": ["column_break0", "column_break1"],
			"left": ["naming_series", "supplier", "custom_po_number", "custom_po_date", "supplier_name", "ewaybill", "supplier_delivery_note", "custom_supplier_delivery_note_date", "custom_supplier_invoice_no", "subcontracting_receipt"],
			"middle": ["posting_date", "posting_time", "set_posting_time", "custom_print_bank_account", "custom_supplier_invoice_date", "custom_supplier_eway_bill_no"],
			"right": ["company", "apply_putaway_rule", "is_return", "is_reverse_charge", "return_against"],
		},
	}
	for doctype, layout in sequences.items():
		setter = frappe.db.get_value(
			"Property Setter",
			{
				"doc_type": doctype,
				"doctype_or_field": "DocType",
				"property": "field_order",
			},
			["name", "value"],
			as_dict=True,
		)
		if not setter or not setter.value:
			continue
		try:
			field_order = json.loads(setter.value)
		except (TypeError, ValueError):
			continue
		section_name = "custom_remarks_section"
		if section_name not in field_order:
			continue
		section_index = field_order.index(section_name)
		prefix = field_order[:section_index]
		excluded = set(layout["left"] + layout["middle"] + layout["right"] + layout["breaks"])
		remaining = [fieldname for fieldname in prefix if fieldname not in excluded]
		field_order = layout["left"] + [layout["breaks"][0]] + layout["middle"] + [layout["breaks"][1]] + layout["right"] + remaining + field_order[section_index:]
		make_property_setter(
			doctype,
			None,
			"field_order",
			json.dumps(field_order),
			"Data",
			for_doctype=True,
		)
	make_property_setter("Purchase Receipt", "column_break_12", "hidden", 1, "Check")


def _date(value):
	return str(value) if value else ""


def _display_date(value):
	return formatdate(value, "dd/MM/yyyy") if value else ""


def _unique(values):
	return list(dict.fromkeys(value for value in values if value))


def _po_details(po_names):
	po_names = _unique(po_names)
	if not po_names:
		return [], []
	rows = frappe.get_all(
		"Purchase Order",
		filters={"name": ["in", po_names]},
		fields=["name", "transaction_date"],
		limit_page_length=0,
	)
	by_name = {row.name: row for row in rows}
	return po_names, [_date(by_name[name].transaction_date) for name in po_names if name in by_name]


def _purchase_receipt_details(items):
	pr_names = _unique(item.get("purchase_receipt") for item in items)
	if not pr_names:
		return [], []
	rows = frappe.get_all(
		"Purchase Receipt",
		filters={"name": ["in", pr_names]},
		fields=["name", "posting_date"],
		limit_page_length=0,
	)
	by_name = {row.name: row for row in rows}
	return pr_names, [_date(by_name[name].posting_date) for name in pr_names if name in by_name]


def _source_values(doctype, items):
	po_names = _unique(item.get("purchase_order") for item in items)
	pr_names, pr_dates = _purchase_receipt_details(items)

	# A Purchase Invoice made from a Receipt should carry the Receipt's saved
	# PO references, including an intentional manual override.  Fall back to
	# the Receipt items for older documents where those fields did not exist.
	if doctype == "Purchase Invoice" and pr_names:
		po_numbers = []
		po_dates = []
		for pr_name in pr_names:
			row = frappe.db.get_value(
				"Purchase Receipt",
				pr_name,
				["custom_po_number", "custom_po_date"],
				as_dict=True,
			)
			if row and row.custom_po_number:
				po_numbers.extend(str(row.custom_po_number).replace("\n", ",").split(","))
				po_dates.extend(str(row.custom_po_date or "").replace("\n", ",").split(","))
		if po_numbers:
			po_numbers = _unique(value.strip() for value in po_numbers)
			po_dates = _unique(value.strip() for value in po_dates)
			if len(po_numbers) == 1 and len(po_dates) == 1:
				return {
					"po_number": po_numbers[0],
					"po_date": po_dates[0],
					"pr_number": ", ".join(pr_names) if len(pr_names) == 1 else "",
					"pr_date": pr_dates[0] if len(pr_dates) == 1 else "",
				}
			return {
				"po_number": "",
				"po_date": "",
				"pr_number": pr_names[0] if len(pr_names) == 1 else "",
				"pr_date": pr_dates[0] if len(pr_dates) == 1 else "",
			}

	po_numbers, po_dates = _po_details(po_names)
	po_number = po_numbers[0] if len(po_names) == 1 else ""
	po_date = po_dates[0] if len(po_names) == 1 and len(po_dates) == 1 else ""
	return {
		"po_number": po_number,
		"po_date": po_date,
		"pr_number": pr_names[0] if len(pr_names) == 1 else "",
		"pr_date": pr_dates[0] if len(pr_dates) == 1 else "",
	}


def _document_dict(doc):
	if isinstance(doc, str):
		return frappe.parse_json(doc)
	return doc


@frappe.whitelist()
def get_purchase_references(doc):
	doc = _document_dict(doc)
	return _source_values(doc.get("doctype"), doc.get("items") or [])


def _previous_source_values(doc):
	if doc.is_new():
		return {}
	previous = frappe.get_doc(doc.doctype, doc.name)
	return _source_values(doc.doctype, previous.get("items") or [])


def _sync_value(doc, fieldname, manual_field, key, expected, previous):
	if doc.get(manual_field):
		return
	current = doc.get(fieldname) or ""
	old = previous.get(key, "")
	# A cleared value on an existing document is an intentional manual clear.
	if not current and old:
		doc.set(manual_field, 1)
		return
	# A directly created document may already contain a user-entered value.
	# Keep it and persist the manual marker instead of treating it as mapped data.
	if current and not previous and current != expected:
		doc.set(manual_field, 1)
		return
	# Preserve an existing value that differs from the previously derived value.
	if current and previous and current != old and current != expected:
		return
	doc.set(fieldname, expected)


def sync_purchase_references(doc, method=None):
	if doc.doctype not in REFERENCE_FIELDS:
		return
	expected = _source_values(doc.doctype, doc.get("items") or [])
	previous = _previous_source_values(doc)
	fields = REFERENCE_FIELDS[doc.doctype]
	_sync_value(doc, fields["po_number"], fields["po_manual"], "po_number", expected["po_number"], previous)
	_sync_value(doc, fields["po_date"], fields["po_manual"], "po_date", expected["po_date"], previous)
	if doc.doctype == "Purchase Invoice":
		_sync_value(doc, fields["pr_number"], fields["pr_manual"], "pr_number", expected["pr_number"], previous)
		_sync_value(doc, fields["pr_date"], fields["pr_manual"], "pr_date", expected["pr_date"], previous)


def validate_purchase_document(doc, method=None):
	"""Keep the existing bank validation and add reference synchronization."""
	from dekure_custom.bank_account import validate_print_bank_account

	validate_print_bank_account(doc, method)
	sync_purchase_references(doc, method)


def get_print_purchase_references(doc):
	"""Return saved scalar references and paired fallback rows for printing."""
	fields = REFERENCE_FIELDS.get(doc.doctype, {})
	values = {key: doc.get(field) for key, field in fields.items()}
	rows = _source_reference_rows(doc.doctype, doc.get("items") or [])
	if not values.get("po_number") and not doc.get(fields.get("po_manual")):
		source = _source_values(doc.doctype, doc.get("items") or [])
		values["po_number"] = source["po_number"]
		values["po_date"] = source["po_date"]
		if not values["po_number"]:
			values["po_references"] = rows["po_references"]
	if doc.doctype == "Purchase Invoice" and not values.get("pr_number") and not doc.get(fields.get("pr_manual")):
		source = _source_values(doc.doctype, doc.get("items") or [])
		values["pr_number"] = source["pr_number"]
		values["pr_date"] = source["pr_date"]
		if not values["pr_number"]:
			values["pr_references"] = rows["pr_references"]
	if values.get("po_number") and values.get("po_date"):
		values["po_references"] = [{"number": values["po_number"], "date": values["po_date"]}]
	if values.get("pr_number") and values.get("pr_date"):
		values["pr_references"] = [{"number": values["pr_number"], "date": values["pr_date"]}]
	for key in ("po_date", "pr_date"):
		if values.get(key):
			values[key] = _display_date(values[key])
	for key in ("po_references", "pr_references"):
		for row in values.get(key, []):
			row["date"] = _display_date(row.get("date"))
	return values


def _source_reference_rows(doctype, items):
	"""Return distinct number/date pairs for print-only multi-reference output."""
	po_names = _unique(item.get("purchase_order") for item in items)
	pr_names = _unique(item.get("purchase_receipt") for item in items)
	po_rows = frappe.get_all(
		"Purchase Order",
		filters={"name": ["in", po_names or [""]]},
		fields=["name", "transaction_date"],
		limit_page_length=0,
	)
	pr_rows = frappe.get_all(
		"Purchase Receipt",
		filters={"name": ["in", pr_names or [""]]},
		fields=["name", "posting_date"],
		limit_page_length=0,
	)
	return {
		"po_references": [
			{"number": row.name, "date": _date(row.transaction_date)}
			for name in po_names
			for row in po_rows
			if row.name == name
		],
		"pr_references": [
			{"number": row.name, "date": _date(row.posting_date)}
			for name in pr_names
			for row in pr_rows
			if row.name == name
		],
	}
