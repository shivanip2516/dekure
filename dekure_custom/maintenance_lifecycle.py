"""Return, replacement, and maintenance-row lifecycle helpers.

Physical stock and accounting remain ERPNext's responsibility.  This module
only maintains the custom equipment references on Maintenance Schedule rows.
"""

from __future__ import annotations

import frappe
from frappe import _
from frappe.model.mapper import get_mapped_doc
from frappe.utils import cint, flt


def _tokens(value):
	if not value:
		return set()
	return {token.strip() for token in str(value).replace(",", "\n").splitlines() if token.strip()}


def _item(row):
	return row.get("custom_maintained_item") or row.get("item_code")


def _serials(row):
	return _tokens(row.get("custom_maintained_serial_no") or row.get("serial_no"))


def _detail_ref(row):
	return row.get("custom_maintenance_schedule_detail") or row.get("maintenance_schedule_detail")


def _schedule_ref(row):
	return row.get("custom_maintenance_schedule") or row.get("maintenance_schedule")


def _schedule_details_for_row(row, source_row=None):
	row = row or {}
	source_row = source_row or {}
	detail = _detail_ref(row) or _detail_ref(source_row)
	schedule = _schedule_ref(row) or _schedule_ref(source_row)
	if detail and frappe.db.exists("Maintenance Schedule Detail", detail):
		if schedule and frappe.db.exists(
			"Maintenance Schedule Detail",
			{"name": detail, "parent": schedule, "parenttype": "Maintenance Schedule"},
		):
			return [(schedule, detail)]
		parent = frappe.db.get_value("Maintenance Schedule Detail", detail, "parent")
		if parent:
			return [(parent, detail)]

	item = _item(row) or _item(source_row)
	serials = _serials(row) or _serials(source_row)
	if not item:
		return []
	filters = {"item_code": item}
	if schedule:
		filters["parent"] = schedule
	details = frappe.get_all(
		"Maintenance Schedule Detail",
		filters=filters,
		fields=["name", "parent", "serial_no"],
		limit_page_length=0,
	)
	return [
		(detail.parent, detail.name)
		for detail in details
		if not serials or serials.intersection(_tokens(detail.serial_no))
	]


def _replacement_qty_already_used(source_name, detail_name, current_name=None):
	total = 0.0
	parents = frappe.get_all(
		"Sales Invoice",
		filters={"custom_replacement_against": source_name, "docstatus": 1},
		pluck="name",
		limit_page_length=0,
	)
	for parent in parents:
		for row in frappe.get_all(
			"Sales Invoice Item",
			filters={"parent": parent, "custom_maintenance_schedule_detail": detail_name},
			fields=["name", "qty"],
			limit_page_length=0,
		):
			if row.name != current_name:
				total += abs(flt(row.qty))
	return total


def _return_source_rows(doc):
	if not doc.return_against:
		return []
	source = frappe.get_doc("Sales Invoice", doc.return_against)
	result = []
	for row in doc.items:
		matched = None
		if row.get("si_detail"):
			matched = next((source_row for source_row in source.items if source_row.name == row.si_detail), None)
		if not matched:
			for source_row in source.items:
				if _detail_ref(row) and _detail_ref(row) == _detail_ref(source_row):
					matched = source_row
					break
				if _item(row) == _item(source_row) and (_serials(row) & _serials(source_row)):
					matched = source_row
					break
		result.append((row, matched))
	return result


def _set_schedule_detail(schedule_name, detail_name, **values):
	if not schedule_name or not detail_name:
		return
	if not frappe.db.exists(
		"Maintenance Schedule Detail",
		{"name": detail_name, "parent": schedule_name, "parenttype": "Maintenance Schedule"},
	):
		return
	frappe.db.set_value("Maintenance Schedule Detail", detail_name, values, update_modified=True)
	frappe.publish_realtime(
		"dekure_maintenance_schedule_updated",
		{"schedule": schedule_name, "details": [detail_name]},
		after_commit=True,
	)


def _mark_returned(doc):
	if not doc.is_return or not cint(doc.update_stock) or doc.docstatus != 1:
		return
	for return_row, source_row in _return_source_rows(doc):
		for schedule_name, detail_name in _schedule_details_for_row(return_row, source_row):
			_set_schedule_detail(schedule_name, detail_name, custom_return_status="Returned")


def _has_submitted_return(detail_name):
	return frappe.db.sql(
		"""
		select sii.name
		from `tabSales Invoice Item` sii
		inner join `tabSales Invoice` si on si.name = sii.parent
		where sii.custom_maintenance_schedule_detail = %s
		  and si.docstatus = 1 and si.is_return = 1 and ifnull(si.update_stock, 0) = 1
		limit 1
		""",
		(detail_name,),
	)


def _recalculate_return_status(doc):
	if not doc.is_return or not cint(doc.update_stock):
		return
	for return_row, source_row in _return_source_rows(doc):
		for schedule_name, detail_name in _schedule_details_for_row(return_row, source_row):
			status = "Returned" if _has_submitted_return(detail_name) else "Active"
			_set_schedule_detail(schedule_name, detail_name, custom_return_status=status)


def validate_replacement_invoice(doc, method=None):
	if not doc.get("custom_replacement_against"):
		return
	if doc.is_return or doc.get("return_against"):
		frappe.throw(_("A Sales Invoice Return cannot also be a replacement invoice. Create the replacement as a separate normal Sales Invoice."))
	source = frappe.get_doc("Sales Invoice", doc.custom_replacement_against)
	if source.docstatus != 1 or not source.is_return or not source.return_against:
		frappe.throw(_("Replacement Against must reference a submitted Sales Invoice Return."))
	if source.customer != doc.customer or source.company != doc.company:
		frappe.throw(_("Replacement customer and company must match the returned invoice."))
	for replacement_row in doc.items:
		item = _item(replacement_row)
		serials = _serials(replacement_row)
		if not item or not serials:
			frappe.throw(_("Replacement items must include the maintained Item and Serial Number."))
		serial_item = frappe.db.get_value("Serial No", next(iter(serials)), "item_code")
		if serial_item and serial_item != item:
			frappe.throw(_("Serial Number {0} does not belong to maintained Item {1}.").format(next(iter(serials)), item))
		matched_details = []
		for source_row in source.items:
			if _item(source_row) == item and (not _serials(source_row) or _serials(source_row) & serials):
				matched_details.extend(_schedule_details_for_row(replacement_row, source_row))
		if not matched_details:
			frappe.throw(_("Replacement items must match the returned maintained Item."))
		for schedule_name, detail_name in matched_details:
			return_qty = sum(
				abs(flt(source_row.qty))
				for source_row in source.items
				if _detail_ref(source_row) == detail_name
			)
			if return_qty and _replacement_qty_already_used(source.name, detail_name, doc.name) + abs(flt(replacement_row.qty)) > return_qty:
				frappe.throw(_("Replacement quantity exceeds the returned quantity for Maintenance Schedule Detail {0}.").format(detail_name))


def _update_replacement_schedule(doc):
	if doc.is_return or not doc.custom_replacement_against or doc.docstatus != 1:
		return
	for replacement_row in doc.items:
		serials = _serials(replacement_row)
		if not serials:
			continue
		for schedule_name, detail_name in _schedule_details_for_row(replacement_row):
			_set_schedule_detail(
				schedule_name,
				detail_name,
				custom_return_status="Active",
				serial_no=next(iter(serials)),
				custom_serial_no=next(iter(serials)),
			)


def on_sales_invoice_submit(doc, method=None):
	if doc.is_return:
		_mark_returned(doc)
	else:
		_update_replacement_schedule(doc)
		_update_delivery_note_replacement_schedule(doc)


def on_sales_invoice_cancel(doc, method=None):
	if doc.is_return:
		_recalculate_return_status(doc)
	elif doc.custom_replacement_against:
		for replacement_row in doc.items:
			for schedule_name, detail_name in _schedule_details_for_row(replacement_row):
				status = "Returned" if _has_submitted_return(detail_name) else "Active"
				_set_schedule_detail(schedule_name, detail_name, custom_return_status=status)


def _update_delivery_note_replacement_schedule(doc):
	"""Reflect a normal invoice created from a Credit Note's replacement DN."""
	from dekure_custom.serial_traceability import serials_from_transaction_item

	for invoice_row in doc.get("items") or []:
		if not invoice_row.get("dn_detail"):
			continue
		dn_item = frappe.db.get_value(
			"Delivery Note Item", invoice_row.dn_detail,
			[
				"parent", "item_code", "custom_source_credit_note",
				"custom_return_delivery_note", "custom_returned_serial_no",
			],
		)
		if not dn_item or not dn_item[2]:
			continue
		dn_name, item_code, credit_name, return_dn_name, returned_serial = dn_item
		dn_flags = frappe.db.get_value("Delivery Note", dn_name, ["docstatus", "is_return"])
		if not dn_flags or dn_flags[0] != 1 or dn_flags[1]:
			continue
		credit = frappe.get_doc("Sales Invoice", credit_name)
		if credit.docstatus != 1 or not credit.is_return:
			continue
		credit_item = next(
			(row for row in credit.items if row.delivery_note == return_dn_name)
			if return_dn_name else None,
			None,
		)
		if not credit_item:
			credit_item = next((row for row in credit.items if row.item_code == item_code), None)
		if not credit_item or not credit_item.dn_detail:
			continue
		return_dn = return_dn_name or credit_item.delivery_note
		return_flags = frappe.db.get_value("Delivery Note", return_dn, ["docstatus", "is_return"])
		if not return_flags or return_flags[0] != 1 or not return_flags[1]:
			continue
		old_serials = _tokens(returned_serial)
		old_serials.update(serials_from_transaction_item("Delivery Note Item", credit_item.dn_detail))
		new_serials = serials_from_transaction_item("Sales Invoice Item", invoice_row.name)
		if not new_serials:
			new_serials = list(_serials(invoice_row))
		if not old_serials or not new_serials:
			continue
		original_dn_item = frappe.db.get_value("Delivery Note Item", credit_item.dn_detail, "dn_detail")
		original_si = credit.return_against
		original_si_item = None
		if original_si and original_dn_item:
			original_si_item = frappe.db.get_value(
				"Sales Invoice Item",
				{"parent": original_si, "dn_detail": original_dn_item},
				"name",
			)
		ref_row = (
			frappe.get_doc("Sales Invoice Item", original_si_item)
			if original_si_item else credit_item
		)
		candidate_details = _schedule_details_for_row(ref_row)
		if not candidate_details:
			candidate_details = _schedule_details_for_row(
				{"item_code": item_code, "serial_no": "\n".join(old_serials)}
			)
		if not candidate_details:
			continue
		old_list = list(old_serials)
		new_list = list(new_serials)
		if len(old_list) == len(new_list):
			serial_pairs = zip(old_list, new_list)
		elif len(old_list) == 1 and len(new_list) == 1:
			serial_pairs = [(old_list[0], new_list[0])]
		else:
			# Never guess when a multi-serial replacement cannot be paired safely.
			continue
		for old_serial, new_serial in serial_pairs:
			for schedule_name, detail_name in candidate_details:
				detail_values = frappe.db.get_value(
					"Maintenance Schedule Detail", detail_name,
					["item_reference", "serial_no", "completion_status"],
				)
				if not detail_values:
					continue
				item_reference, current_serial, completion_status = detail_values
				if completion_status == "Fully Completed" or old_serial not in _tokens(current_serial):
					continue
				_set_schedule_detail(
					schedule_name,
					detail_name,
					custom_return_status="Active",
					serial_no=new_serial,
					custom_serial_no=new_serial,
				)
				if item_reference:
					frappe.db.set_value(
						"Maintenance Schedule Item", item_reference,
						{"serial_no": new_serial, "custom_serial_no": new_serial},
						update_modified=True,
					)


def on_delivery_note_submit(doc, method=None):
	if not doc.is_return or doc.docstatus != 1:
		return
	from dekure_custom.serial_traceability import serials_from_transaction_item
	for row in doc.get("items") or []:
		serials = set(serials_from_transaction_item("Delivery Note Item", row.name))
		if not serials:
			continue
		for detail in frappe.get_all(
			"Maintenance Schedule Detail",
			filters={"item_code": row.item_code},
			fields=["name", "parent", "serial_no"],
			limit_page_length=0,
		):
			if serials.intersection(_tokens(detail.serial_no)):
				_set_schedule_detail(detail.parent, detail.name, custom_return_status="Returned")


def on_delivery_note_cancel(doc, method=None):
	if not doc.is_return:
		return
	for row in doc.get("items") or []:
		for detail in frappe.get_all(
			"Maintenance Schedule Detail",
			filters={"item_code": row.item_code},
			fields=["name", "parent", "serial_no"],
			limit_page_length=0,
		):
			if _has_submitted_return(detail.name):
				_set_schedule_detail(detail.parent, detail.name, custom_return_status="Returned")
			else:
				_set_schedule_detail(detail.parent, detail.name, custom_return_status="Active")


@frappe.whitelist()
def can_create_replacement_sales_invoice(source_name):
	doc = frappe.get_doc("Sales Invoice", source_name)
	return bool(doc.docstatus == 1 and doc.is_return and doc.return_against and not doc.custom_replacement_against)


@frappe.whitelist()
def make_replacement_sales_invoice(source_name):
	source = frappe.get_doc("Sales Invoice", source_name)
	if not can_create_replacement_sales_invoice(source_name):
		frappe.throw(_("Only a submitted Sales Invoice Return can create a replacement invoice."))

	def update_invoice(source_row, target_row, parent):
		target_row.qty = abs(flt(source_row.qty))
		target_row.rate = abs(flt(source_row.rate))
		target_row.custom_maintained_item = source_row.custom_maintained_item
		target_row.custom_maintained_item_name = source_row.custom_maintained_item_name
		target_row.custom_maintenance_schedule = source_row.custom_maintenance_schedule
		target_row.custom_maintenance_schedule_detail = source_row.custom_maintenance_schedule_detail

	def postprocess(source_doc, target_doc):
		target_doc.is_return = 0
		target_doc.return_against = None
		target_doc.custom_replacement_against = source.name
		target_doc.run_method("set_missing_values")
		target_doc.run_method("calculate_taxes_and_totals")

	return get_mapped_doc(
		"Sales Invoice",
		source_name,
		{
			"Sales Invoice": {"doctype": "Sales Invoice"},
			"Sales Invoice Item": {"doctype": "Sales Invoice Item", "postprocess": update_invoice},
		},
		postprocess=postprocess,
	)
