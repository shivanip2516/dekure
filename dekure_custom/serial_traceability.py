"""Resolve delivered Serial Numbers from submitted stock transactions."""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import flt
from erpnext.stock.doctype.serial_no.serial_no import get_serial_nos


def normalize_serials(value):
	if not value:
		return []
	if isinstance(value, (list, tuple, set)):
		values = value
	else:
		values = str(value).replace(",", "\n").splitlines()
	return list(dict.fromkeys(str(item).strip() for item in values if str(item).strip()))


def serials_from_bundle(bundle_name):
	if not bundle_name or not frappe.db.exists("Serial and Batch Bundle", bundle_name):
		return []
	return normalize_serials(frappe.get_doc("Serial and Batch Bundle", bundle_name).get_serial_nos())


def serials_from_transaction_item(doctype, name):
	row = frappe.db.get_value(doctype, name, ["serial_and_batch_bundle", "serial_no"])
	if not row:
		return []
	bundle, legacy = row
	return serials_from_bundle(bundle) or normalize_serials(legacy)


def delivery_note_serials_for_sales_order_item(sales_order_item):
	rows = frappe.get_all(
		"Delivery Note Item",
		filters={"so_detail": sales_order_item},
		fields=["name", "parent"],
		limit_page_length=0,
	)
	serials = []
	refs = []
	for row in rows:
		if frappe.db.get_value("Delivery Note", row.parent, "docstatus") != 1:
			continue
		if frappe.db.get_value("Delivery Note", row.parent, "is_return"):
			continue
		serials.extend(serials_from_transaction_item("Delivery Note Item", row.name))
		refs.append(row.name)
	return list(dict.fromkeys(serials)), refs


def resolve_sales_invoice_item(item):
	"""Return serials and exact source references for one submitted SI item."""
	refs = []
	if item.get("dn_detail"):
		serials = serials_from_transaction_item("Delivery Note Item", item.dn_detail)
		refs.append(item.dn_detail)
		if serials:
			dn_qty = frappe.db.get_value("Delivery Note Item", item.dn_detail, "qty")
			if flt(item.qty) < min(flt(dn_qty), len(serials)):
				return [], refs
		return serials, refs
	serials = serials_from_transaction_item("Sales Invoice Item", item.name)
	return list(dict.fromkeys(serials)), refs


def populate_sales_invoice_serials(doc):
	"""Expose delivered serials without copying the source stock bundle."""
	for item in doc.get("items") or []:
		serials, _ = resolve_sales_invoice_item(item)
		if serials:
			item.custom_delivered_serial_nos = "\n".join(serials)


def seed_sales_invoice_selector_serials(doc):
	"""Seed ERPNext's existing selector without reusing the Delivery Note bundle.

	The selector reads ``serial_no`` when the invoice has no own bundle.  Once
	the user confirms the popup, ERPNext creates the Sales Invoice's own
	bundle through its standard API.  Stock-updating invoices are excluded so
	their physical allocation remains entirely standard.
	"""
	if doc.get("update_stock"):
		return

	for item in doc.get("items") or []:
		if item.get("serial_and_batch_bundle") or item.get("serial_no"):
			continue
		serials, _ = resolve_sales_invoice_item(item)
		if serials:
			item.serial_no = "\n".join(serials)


@frappe.whitelist()
def get_delivered_serials_for_invoice(invoice_name):
	"""Resolve missing display values without changing the invoice in storage."""
	frappe.has_permission("Sales Invoice", "read", throw=True)
	invoice = frappe.get_doc("Sales Invoice", invoice_name)
	return {
		item.name: "\n".join(resolve_sales_invoice_item(item)[0])
		for item in invoice.get("items") or []
		if item.name
	}


@frappe.whitelist()
def make_sales_invoice_from_delivery_note(source_name, target_doc=None, args=None):
	"""Map a Delivery Note to Sales Invoice and expose bundle serials immediately.

	ERPNext deliberately does not copy the Delivery Note's posted Serial and
	Batch Bundle onto the invoice.  Keep that stock allocation untouched and
	populate only the read-only traceability field on the mapped invoice.
	"""
	from erpnext.stock.doctype.delivery_note.delivery_note import make_sales_invoice

	doc = make_sales_invoice(source_name, target_doc=target_doc, args=args)
	populate_sales_invoice_serials(doc)
	seed_sales_invoice_selector_serials(doc)
	return doc


def resolve_schedule_item(schedule_item):
	"""Resolve only serials belonging to the exact source row, never by item alone."""
	if schedule_item.get("custom_sales_order_item"):
		serials, refs = delivery_note_serials_for_sales_order_item(schedule_item.custom_sales_order_item)
		return serials, {"delivery_note_items": refs}
	if schedule_item.get("serial_and_batch_bundle"):
		return serials_from_bundle(schedule_item.serial_and_batch_bundle), {"delivery_note_items": []}
	if schedule_item.get("serial_no"):
		return normalize_serials(schedule_item.serial_no), {"delivery_note_items": []}
	return [], {"delivery_note_items": []}


def populate_schedule_item_serials(schedule_item):
	serials, refs = resolve_schedule_item(schedule_item)
	if not serials:
		if frappe.get_cached_value("Item", schedule_item.item_code, "has_serial_no"):
			frappe.throw(
				_("No submitted Delivery Note Serial Number was found for Sales Order Item {0}.").format(
					schedule_item.custom_sales_order_item or schedule_item.item_code
				)
			)
		return [], refs
	schedule_item.serial_no = ", ".join(serials)
	schedule_item.custom_serial_no = serials[0] if len(serials) == 1 else None
	return serials, refs
