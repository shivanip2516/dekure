"""Safe Customer-to-Lead information retrieval for Existing Customer leads."""

from __future__ import annotations

import json

import frappe


CUSTOMER_FIELDS = {
	"customer_name": "company_name",
	"industry": "industry",
	"territory": "territory",
	"market_segment": "market_segment",
	"website": "website",
	"gender": "gender",
}

CONTACT_FIELDS = {
	"salutation": "salutation",
	"first_name": "first_name",
	"middle_name": "middle_name",
	"last_name": "last_name",
	"gender": "gender",
	"designation": "job_title",
	"email_id": "email_id",
	"mobile_no": "mobile_no",
	"phone": "phone",
}

ADDRESS_FIELDS = {
	"city": "city",
	"state": "state",
	"country": "country",
}


def ensure_lead_customer_layout():
	"""Keep the existing Lead fields together without adding layout breaks."""
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	meta = frappe.get_meta("Lead", cached=False)
	field_order = [field.fieldname for field in meta.fields]
	setter = frappe.db.get_value(
		"Property Setter",
		{"doc_type": "Lead", "doctype_or_field": "DocType", "property": "field_order"},
		"value",
	)
	if setter:
		try:
			field_order = json.loads(setter)
		except (TypeError, ValueError):
			pass
	fields = ["utm_source", "customer"]
	field_order = [fieldname for fieldname in field_order if fieldname not in fields]
	if "gender" not in field_order:
		return
	position = field_order.index("gender") + 1
	field_order[position:position] = fields
	make_property_setter(
		"Lead", None, "field_order", json.dumps(field_order), "Data", for_doctype=True
	)
	frappe.clear_cache(doctype="Lead")


def ensure_existing_customer_source():
	"""Provision the source used by the Existing Customer Lead workflow."""
	if not frappe.db.exists("DocType", "UTM Source"):
		return
	if frappe.db.exists("UTM Source", "Existing Customer"):
		return

	frappe.get_doc({"doctype": "UTM Source", "name": "Existing Customer"}).insert(
		ignore_permissions=True
	)


def ensure_lead_customer_dependency():
	"""Keep From Customer visibility synchronized on every compatible site."""
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	meta = frappe.get_meta("Lead", cached=False)
	if not meta.has_field("utm_source") or not meta.has_field("customer"):
		return

	make_property_setter(
		"Lead",
		"customer",
		"depends_on",
		"eval:doc.utm_source == 'Existing Customer'",
		"Data",
	)
	make_property_setter("Lead", "customer", "hidden", 0, "Check")
	frappe.clear_cache(doctype="Lead")


def _primary_contact(customer):
	name = frappe.db.get_value("Customer", customer, "customer_primary_contact")
	if name and frappe.db.exists("Contact", name):
		linked = frappe.db.exists(
			"Dynamic Link",
			{"parenttype": "Contact", "parent": name, "link_doctype": "Customer", "link_name": customer},
		)
		if linked:
			return name

	rows = frappe.get_all(
		"Contact",
		filters=[
			["Dynamic Link", "link_doctype", "=", "Customer"],
			["Dynamic Link", "link_name", "=", customer],
		],
		fields=["name"],
		order_by="is_primary_contact DESC, creation ASC",
		limit_page_length=0,
	)
	primary = [row.name for row in rows if frappe.db.get_value("Contact", row.name, "is_primary_contact")]
	if len(primary) == 1:
		return primary[0]
	return rows[0].name if len(rows) == 1 else None


def _primary_address(customer):
	name = frappe.db.get_value("Customer", customer, "customer_primary_address")
	if name and frappe.db.exists("Address", name):
		linked = frappe.db.exists(
			"Dynamic Link",
			{"parenttype": "Address", "parent": name, "link_doctype": "Customer", "link_name": customer},
		)
		if linked:
			return name

	rows = frappe.get_all(
		"Address",
		filters=[
			["Dynamic Link", "link_doctype", "=", "Customer"],
			["Dynamic Link", "link_name", "=", customer],
		],
		fields=["name"],
		order_by="creation ASC",
		limit_page_length=0,
	)
	return rows[0].name if len(rows) == 1 else None


@frappe.whitelist()
def get_customer_lead_data(customer):
	if not customer:
		return {"values": {}, "customer": customer}
	if not frappe.has_permission("Customer", "read", customer):
		frappe.throw(frappe._("Not permitted to read Customer {0}").format(customer))

	customer_doc = frappe.get_doc("Customer", customer)
	lead_meta = frappe.get_meta("Lead", cached=False)
	values = {}

	for source, target in CUSTOMER_FIELDS.items():
		if lead_meta.has_field(target) and customer_doc.get(source):
			values[target] = customer_doc.get(source)

	contact_name = _primary_contact(customer)
	if contact_name and frappe.has_permission("Contact", "read", contact_name):
		contact = frappe.get_doc("Contact", contact_name)
		for source, target in CONTACT_FIELDS.items():
			if lead_meta.has_field(target) and contact.get(source):
				values[target] = contact.get(source)
	else:
		for source, target in (("email_id", "email_id"), ("mobile_no", "mobile_no")):
			if lead_meta.has_field(target) and customer_doc.get(source):
				values[target] = customer_doc.get(source)

	address_name = _primary_address(customer)
	if address_name and frappe.has_permission("Address", "read", address_name):
		address = frappe.get_doc("Address", address_name)
		for source, target in ADDRESS_FIELDS.items():
			if lead_meta.has_field(target) and address.get(source):
				values[target] = address.get(source)

	return {"values": values, "customer": customer, "contact": contact_name, "address": address_name}
