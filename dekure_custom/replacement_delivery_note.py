"""Create a normal Delivery Note for equipment returned against a Sales Order."""

from __future__ import annotations

import frappe
from frappe import _
from frappe.model.mapper import get_mapped_doc
from frappe.utils import flt

from dekure_custom.serial_traceability import serials_from_transaction_item


def _returned_rows(sales_order):
	return frappe.get_all(
		"Delivery Note Item",
		filters={"against_sales_order": sales_order, "so_detail": ["is", "set"]},
		fields=["name", "parent", "so_detail", "qty", "creation"],
		limit_page_length=0,
	)


def _eligible_by_item(sales_order):
	"""Return eligible quantity and serials keyed by exact Sales Order Item."""
	rows = _returned_rows(sales_order)
	returned = {}
	post_return_deliveries = {}
	return_times = {}

	for row in rows:
		parent = frappe.db.get_value("Delivery Note", row.parent, ["docstatus", "is_return"])
		if not parent or parent[0] != 1:
			continue
		so_detail = row.so_detail
		if parent[1]:
			returned.setdefault(so_detail, {"qty": 0.0, "serials": [], "refs": []})
			returned[so_detail]["qty"] += abs(flt(row.qty))
			returned[so_detail]["serials"].extend(serials_from_transaction_item("Delivery Note Item", row.name))
			returned[so_detail]["refs"].append(row.parent)
			return_times[so_detail] = min(return_times.get(so_detail, row.creation), row.creation)
		else:
			post_return_deliveries.setdefault(so_detail, {"qty": 0.0, "serials": []})
			post_return_deliveries[so_detail]["qty"] += max(flt(row.qty), 0.0)
			post_return_deliveries[so_detail]["serials"].extend(
				serials_from_transaction_item("Delivery Note Item", row.name)
			)

	eligible = {}
	for so_detail, data in returned.items():
		# Positive rows created after the return are replacement deliveries;
		# original deliveries are not counted against the returned allowance.
		post_qty = 0.0
		post_serials = []
		for row in rows:
			if row.so_detail != so_detail or row.creation <= return_times[so_detail]:
				continue
			parent = frappe.db.get_value("Delivery Note", row.parent, ["docstatus", "is_return"])
			if parent and parent[0] == 1 and not parent[1]:
				post_qty += max(flt(row.qty), 0.0)
				post_serials.extend(serials_from_transaction_item("Delivery Note Item", row.name))
		remaining = max(data["qty"] - post_qty, 0.0)
		remaining_serials = [serial for serial in dict.fromkeys(data["serials"]) if serial not in post_serials]
		eligible[so_detail] = {"qty": remaining, "serials": remaining_serials, "return_refs": data["refs"]}
	return eligible


@frappe.whitelist()
def get_eligible_replacement_items(source_name):
	frappe.has_permission("Sales Order", "read", source_name, throw=True)
	return [
		{"sales_order_item": item, "qty": values["qty"], "serials": values["serials"]}
		for item, values in _eligible_by_item(source_name).items()
		if values["qty"] > 0
	]


@frappe.whitelist()
def make_replacement_delivery_note(source_name, target_doc=None):
	frappe.has_permission("Sales Order", "read", source_name, throw=True)
	source = frappe.get_doc("Sales Order", source_name)
	if source.docstatus != 1:
		frappe.throw(_("Only a submitted Sales Order can create a replacement Delivery Note."))

	eligible = _eligible_by_item(source.name)
	eligible = {key: value for key, value in eligible.items() if value["qty"] > 0}
	if not eligible:
		frappe.throw(_("No returned quantity remains eligible for replacement delivery."))

	def condition(row):
		return row.name in eligible

	def update_item(source_row, target_row, parent):
		allocation = eligible[source_row.name]
		target_row.qty = allocation["qty"]
		target_row.so_detail = source_row.name
		target_row.against_sales_order = source.name
		# Keep the physical serial selection empty; the user chooses the
		# replacement serial through ERPNext's existing Pick Serial / Batch No UI.
		target_row.serial_no = ""
		target_row.serial_and_batch_bundle = None

	doc = get_mapped_doc(
		"Sales Order",
		source.name,
		{
			"Sales Order": {"doctype": "Delivery Note", "validation": {"docstatus": ["=", 1]}},
			"Sales Order Item": {
				"doctype": "Delivery Note Item",
				"field_map": {"name": "so_detail", "parent": "against_sales_order"},
				"condition": condition,
				"postprocess": update_item,
			},
		},
		target_doc,
	)
	doc.run_method("set_missing_values")
	doc.run_method("set_po_nos")
	doc.run_method("calculate_taxes_and_totals")
	return doc


def _eligible_invoice_rows(invoice_name):
	invoice_items = frappe.get_all(
		"Sales Invoice Item",
		filters={"parent": invoice_name},
		fields=["name", "item_code", "delivery_note", "dn_detail", "sales_order", "so_detail"],
		limit_page_length=0,
	)
	eligible = []
	for invoice_item in invoice_items:
		if not invoice_item.dn_detail or not invoice_item.delivery_note:
			continue
		returns = frappe.get_all(
			"Delivery Note Item",
			filters={"so_detail": invoice_item.so_detail, "item_code": invoice_item.item_code},
			fields=["name", "parent", "qty", "creation"],
			limit_page_length=0,
		)
		returned_qty = 0.0
		returned_serials = []
		return_times = []
		return_refs = []
		for row in returns:
			parent = frappe.db.get_value("Delivery Note", row.parent, ["docstatus", "is_return", "return_against"])
			if not parent or parent[0] != 1 or not parent[1] or parent[2] != invoice_item.delivery_note:
				continue
			returned_qty += abs(flt(row.qty))
			returned_serials.extend(serials_from_transaction_item("Delivery Note Item", row.name))
			return_times.append(row.creation)
			return_refs.append(row.parent)
		if not returned_qty:
			continue

		replacement_qty = 0.0
		replacement_serials = []
		for row in returns:
			if not return_times or row.creation <= min(return_times):
				continue
			parent = frappe.db.get_value("Delivery Note", row.parent, ["docstatus", "is_return", "return_against"])
			if parent and parent[0] == 1 and not parent[1]:
				replacement_qty += max(flt(row.qty), 0.0)
				replacement_serials.extend(serials_from_transaction_item("Delivery Note Item", row.name))
		remaining_serials = [s for s in dict.fromkeys(returned_serials) if s not in replacement_serials]
		remaining_qty = max(returned_qty - replacement_qty, 0.0)
		if remaining_qty:
			eligible.append({
				"invoice_item": invoice_item,
				"qty": remaining_qty,
				"serials": remaining_serials,
				"return_refs": list(dict.fromkeys(return_refs)),
			})
	return eligible


@frappe.whitelist()
def get_eligible_replacement_items_for_invoice(source_name):
	frappe.has_permission("Sales Invoice", "read", source_name, throw=True)
	invoice = frappe.get_doc("Sales Invoice", source_name)
	if invoice.docstatus != 1 or invoice.is_return:
		return []
	return [
		{
			"sales_invoice_item": row["invoice_item"].name,
			"qty": row["qty"],
			"serials": row["serials"],
			"return_delivery_notes": row["return_refs"],
		}
		for row in _eligible_invoice_rows(source_name)
	]


@frappe.whitelist()
def make_replacement_delivery_note_from_invoice(source_name, target_doc=None):
	frappe.has_permission("Sales Invoice", "read", source_name, throw=True)
	invoice = frappe.get_doc("Sales Invoice", source_name)
	if invoice.docstatus != 1 or invoice.is_return:
		frappe.throw(_("Only a submitted normal Sales Invoice can create a replacement Delivery Note."))
	eligible = _eligible_invoice_rows(source_name)
	if not eligible:
		frappe.throw(_("No returned quantity remains eligible for replacement delivery."))
	by_item = {row["invoice_item"].name: row for row in eligible}

	def condition(row):
		return row.name in by_item

	def update_item(source_row, target_row, parent):
		allocation = by_item[source_row.name]
		target_row.qty = allocation["qty"]
		target_row.si_detail = source_row.name
		target_row.against_sales_order = source_row.sales_order
		target_row.so_detail = source_row.so_detail
		target_row.serial_no = ""
		target_row.serial_and_batch_bundle = None

	doc = get_mapped_doc(
		"Sales Invoice",
		source_name,
		{
			"Sales Invoice": {"doctype": "Delivery Note", "validation": {"docstatus": ["=", 1]}},
			"Sales Invoice Item": {
				"doctype": "Delivery Note Item",
				"condition": condition,
				"postprocess": update_item,
			},
		},
		target_doc,
	)
	doc.run_method("set_missing_values")
	doc.run_method("set_po_nos")
	doc.run_method("calculate_taxes_and_totals")
	return doc


def _eligible_credit_rows(credit_note_name):
	eligible = []
	for item in frappe.get_all(
		"Sales Invoice Item",
		filters={"parent": credit_note_name, "qty": ["<", 0]},
		fields=["name", "item_code", "qty", "delivery_note", "dn_detail", "sales_order", "so_detail"],
		limit_page_length=0,
	):
		if not item.delivery_note or not item.dn_detail:
			continue
		# Depending on how the Credit Note was created, delivery_note/dn_detail
		# either point directly to the Return Delivery Note row or to the
		# original row. Support both standard ERPNext mapping shapes.
		linked_parent = frappe.db.get_value(
			"Delivery Note", item.delivery_note, ["docstatus", "is_return", "return_against"]
		)
		if linked_parent and linked_parent[0] == 1 and linked_parent[1]:
			return_rows = frappe.get_all(
				"Delivery Note Item",
				filters={"name": item.dn_detail, "parent": item.delivery_note},
				fields=["name", "parent", "qty", "creation", "item_code"],
				limit_page_length=0,
			)
		else:
			return_rows = frappe.get_all(
				"Delivery Note Item",
				filters={"dn_detail": item.dn_detail},
				fields=["name", "parent", "qty", "creation", "item_code"],
				limit_page_length=0,
			)
		valid_return_rows = []
		for row in return_rows:
			return_parent = frappe.db.get_value(
				"Delivery Note", row.parent, ["docstatus", "is_return", "return_against"]
			)
			if (
				return_parent
				and return_parent[0] == 1
				and return_parent[1]
				and (
					(row.parent == item.delivery_note and linked_parent and linked_parent[1])
					or return_parent[2] == item.delivery_note
				)
			):
				valid_return_rows.append(row)
		return_rows = valid_return_rows
		if not return_rows:
			continue
		returned_qty = min(abs(flt(item.qty)), sum(abs(flt(row.qty)) for row in return_rows))
		returned_serials = []
		for row in return_rows:
			returned_serials.extend(serials_from_transaction_item("Delivery Note Item", row.name))
		return_creation = min(row.creation for row in return_rows)
		return_refs = list(dict.fromkeys(row.parent for row in return_rows))
		replacement_qty = 0.0
		replacement_serials = []
		for row in frappe.get_all(
			"Delivery Note Item",
			filters={"so_detail": item.so_detail, "item_code": item.item_code},
			fields=["name", "parent", "qty", "creation"],
			limit_page_length=0,
		):
			if row.creation <= return_creation:
				continue
			parent = frappe.db.get_value("Delivery Note", row.parent, ["docstatus", "is_return"])
			if parent and parent[0] == 1 and not parent[1]:
				replacement_qty += max(flt(row.qty), 0.0)
				replacement_serials.extend(serials_from_transaction_item("Delivery Note Item", row.name))
		remaining_qty = max(returned_qty - replacement_qty, 0.0)
		remaining_serials = [s for s in dict.fromkeys(returned_serials) if s not in replacement_serials]
		if remaining_qty:
			eligible.append({
				"invoice_item": item,
				"qty": remaining_qty,
				"serials": remaining_serials,
				"return_refs": return_refs,
			})
	return eligible


@frappe.whitelist()
def get_eligible_replacement_delivery_notes_for_credit_note(source_name):
	frappe.has_permission("Sales Invoice", "read", source_name, throw=True)
	credit_note = frappe.get_doc("Sales Invoice", source_name)
	if credit_note.docstatus != 1 or not credit_note.is_return:
		return []
	return [
		{
			"credit_note_item": row["invoice_item"].name,
			"qty": row["qty"],
			"serials": row["serials"],
			"return_delivery_notes": row["return_refs"],
		}
		for row in _eligible_credit_rows(source_name)
	]


@frappe.whitelist()
def make_delivery_note_from_credit_note(source_name, target_doc=None):
	frappe.has_permission("Sales Invoice", "read", source_name, throw=True)
	frappe.has_permission("Delivery Note", "create", throw=True)
	credit_note = frappe.get_doc("Sales Invoice", source_name)
	if credit_note.docstatus != 1 or not credit_note.is_return:
		frappe.throw(_("Only a submitted Credit Note can create a Delivery Note."))
	eligible = _eligible_credit_rows(source_name)
	if not eligible:
		frappe.throw(_("No returned and credited quantity remains eligible for replacement delivery."))
	by_item = {row["invoice_item"].name: row for row in eligible}

	def condition(row):
		return row.name in by_item

	def update_item(source_row, target_row, parent):
		allocation = by_item[source_row.name]
		target_row.qty = allocation["qty"]
		# This is a new normal delivery after a return. Do not link it as a
		# delivery against the Credit Note item: its negative qty would be used
		# by ERPNext's standard over-delivery validation. Keep traceability in
		# the dedicated custom references instead.
		target_row.against_sales_invoice = None
		target_row.si_detail = None
		target_row.against_sales_order = source_row.sales_order
		target_row.so_detail = source_row.so_detail
		target_row.serial_no = ""
		target_row.serial_and_batch_bundle = None
		target_row.custom_source_credit_note = credit_note.name
		target_row.custom_return_delivery_note = (
			allocation["return_refs"][0] if allocation["return_refs"] else None
		)
		target_row.custom_original_sales_invoice = credit_note.return_against
		target_row.custom_returned_serial_no = (
			allocation["serials"][0] if len(allocation["serials"]) == 1 else None
		)

	doc = get_mapped_doc(
		"Sales Invoice", source_name,
		{
			"Sales Invoice": {"doctype": "Delivery Note", "validation": {"docstatus": ["=", 1]}},
			"Sales Invoice Item": {
				"doctype": "Delivery Note Item", "condition": condition, "postprocess": update_item
			},
		},
		target_doc,
	)
	doc.run_method("set_missing_values")
	doc.run_method("set_po_nos")
	doc.run_method("calculate_taxes_and_totals")
	for item in doc.get("items") or []:
		if item.get("custom_source_credit_note") == credit_note.name:
			# set_missing_values must not turn the Credit Note into the billing
			# document for this new normal Delivery Note.
			item.against_sales_invoice = None
			item.si_detail = None
	return doc
