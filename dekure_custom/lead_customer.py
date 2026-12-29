"""Safe Customer-to-Lead information retrieval for Existing Customer leads."""

from __future__ import annotations

import json

import frappe


SOURCE_LEAD_FIELDS = {
	"Opportunity": "custom_source_lead",
	"Quotation": "custom_source_lead",
}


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


def ensure_customer_mapping_fields():
	"""Add only the source Lead links needed when a Customer is the party."""
	from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

	for doctype, fieldname in SOURCE_LEAD_FIELDS.items():
		definition = {
			"fieldname": fieldname,
			"fieldtype": "Link",
			"label": "Source Lead",
			"options": "Lead",
			"insert_after": "party_name",
			"read_only": 1,
			"hidden": 1,
			"module": "Dekure Custom",
		}
		matches = frappe.get_all(
			"Custom Field", filters={"dt": doctype, "fieldname": fieldname},
			pluck="name", limit_page_length=0,
		)
		if len(matches) > 1:
			frappe.throw(frappe._("Duplicate Custom Fields found for {0}.{1}").format(doctype, fieldname))
		if not matches:
			create_custom_fields({doctype: [definition]}, ignore_validate=True, update=False)
			continue
		field = frappe.get_doc("Custom Field", matches[0])
		changes = {key: value for key, value in definition.items() if field.get(key) != value}
		if changes:
			field.update(changes)
			field.flags.ignore_validate = True
			field.save(ignore_permissions=True, ignore_version=True)
		frappe.db.updatedb(doctype)
		frappe.clear_cache(doctype=doctype)


def _valid_link_target(link_doctype, link_name):
	if not link_doctype or not link_name or not frappe.db.exists("DocType", link_doctype):
		return False
	return bool(frappe.db.exists(link_doctype, link_name))


def sanitize_existing_customer_links(doc, method=None):
	"""Remove only confirmed-invalid links before a new Existing Customer Lead is linked."""
	if doc.get("utm_source") != "Existing Customer" or not doc.get("customer"):
		return

	for parenttype in ("Contact", "Address"):
		parents = frappe.get_all(
			"Dynamic Link",
			filters={
				"parenttype": parenttype,
				"link_doctype": "Customer",
				"link_name": doc.customer,
			},
			pluck="parent",
			limit_page_length=0,
		)
		for parent_name in set(parents):
			linked_doc = frappe.get_doc(parenttype, parent_name)
			clean_links = []
			seen = set()
			changed = False
			for link in linked_doc.get("links") or []:
				key = (link.link_doctype, link.link_name)
				if key in seen or not _valid_link_target(*key):
					changed = True
					continue
				seen.add(key)
				clean_links.append(link)
			if changed:
				linked_doc.set("links", clean_links)
				linked_doc.save(ignore_permissions=True)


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


def _set_if_present(doc, fieldname, value):
	if doc.meta.has_field(fieldname) and value not in (None, ""):
		doc.set(fieldname, value)


def _refresh_customer_tax_details(target):
	"""Re-evaluate party/GST details after the Customer address is mapped.

	The standard Lead mapper calculates party details while the party is still
	``Lead``.  For an Existing Customer lead that leaves the target with the
	Lead's place of supply (or an old tax template).  Ask ERPNext's normal party
	details API to recalculate from the selected Customer and the explicitly
	mapped addresses.  India Compliance's regional hook is called by that API,
	so POS and the GST template are determined by the installed rules rather
	than by custom state/rate logic.
	"""
	if target.doctype not in ("Opportunity", "Quotation"):
		return
	party = target.get("party_name")
	if not party or target.doctype == "Opportunity" and target.get("opportunity_from") != "Customer":
		return
	company = target.get("company")
	if not company:
		# Opportunity does not require a company and cannot have a GST/POS
		# calculation until one is selected by the user.
		return

	from erpnext.accounts.party import get_party_details

	details = get_party_details(
		party=party,
		party_type="Customer",
		company=company,
		doctype=target.doctype,
		ignore_permissions=bool(getattr(target.flags, "ignore_permissions", False)),
		fetch_payment_terms_template=False,
		party_address=target.get("customer_address"),
		company_address=target.get("company_address"),
		shipping_address=target.get("shipping_address_name"),
	)

	# Keep the explicitly selected Customer addresses/contact as the source of
	# truth, while accepting the standard display and GST-derived values.
	fields = (
		"company_address",
		"company_gstin",
		"gst_category",
		"tax_category",
		"tax_id",
		"place_of_supply",
		"address_display",
		"shipping_address",
		"shipping_address_name",
		"customer_address",
		"taxes_and_charges",
	)
	for fieldname in fields:
		value = details.get(fieldname)
		if (
			target.meta.has_field(fieldname)
			and fieldname == "taxes_and_charges"
			and fieldname in details
		):
			target.set(fieldname, value or "")
		elif target.meta.has_field(fieldname) and value not in (None, ""):
			target.set(fieldname, value)

	# India Compliance returns the resolved template rows along with the
	# template name.  Replace only the freshly mapped document's rows so stale
	# Lead-derived GST rows cannot survive into the Quotation.
	if target.meta.has_field("taxes") and "taxes" in details:
		target.set("taxes", details.taxes or [])


def _apply_customer_party(source_lead, target):
	"""Apply one selected Customer's party details to a mapped CRM document."""
	customer = source_lead.get("customer")
	if not customer or source_lead.get("utm_source") != "Existing Customer":
		return target
	if not frappe.has_permission("Customer", "read", customer):
		frappe.throw(frappe._("Not permitted to read Customer {0}").format(customer))

	customer_doc = frappe.get_doc("Customer", customer)
	if target.doctype == "Opportunity":
		target.opportunity_from = "Customer"
		target.party_name = customer
	else:
		target.quotation_to = "Customer"
		target.party_name = customer
	_set_if_present(target, "customer_name", customer_doc.customer_name or customer)
	_set_if_present(target, "territory", customer_doc.territory)
	_set_if_present(target, "customer_group", customer_doc.customer_group)
	_set_if_present(target, "tax_id", customer_doc.tax_id)
	_set_if_present(target, "tax_category", customer_doc.tax_category)
	_set_if_present(target, "custom_source_lead", source_lead.name)

	address_name = _primary_address(customer)
	contact_name = _primary_contact(customer)
	if address_name and frappe.has_permission("Address", "read", address_name):
		address = frappe.get_doc("Address", address_name)
		_set_if_present(target, "customer_address", address_name)
		_set_if_present(target, "shipping_address_name", address_name)
		_set_if_present(target, "address_display", address.get_display())
		_set_if_present(target, "shipping_address", address.get_display())
	if contact_name and frappe.has_permission("Contact", "read", contact_name):
		contact = frappe.get_doc("Contact", contact_name)
		contact_display = contact.get("full_name")
		if not contact_display:
			from frappe.contacts.doctype.contact.contact import get_full_name

			contact_display = get_full_name(
				contact.get("first_name"),
				contact.get("middle_name"),
				contact.get("last_name"),
				contact.get("company_name"),
			)
		_set_if_present(target, "contact_person", contact_name)
		_set_if_present(target, "contact_display", contact_display)
		_set_if_present(target, "contact_email", contact.email_id)
		_set_if_present(target, "contact_mobile", contact.mobile_no or contact.phone)
	_refresh_customer_tax_details(target)
	if target.doctype == "Quotation" and target.meta.has_field("taxes"):
		target.run_method("calculate_taxes_and_totals")
	return target


@frappe.whitelist()
def make_opportunity_from_lead(source_name, target_doc=None):
	from erpnext.crm.doctype.lead.lead import make_opportunity

	source = frappe.get_doc("Lead", source_name)
	target = make_opportunity(source_name, target_doc=target_doc)
	return _apply_customer_party(source, target)


@frappe.whitelist()
def make_quotation_from_lead(source_name, target_doc=None):
	from erpnext.crm.doctype.lead.lead import make_quotation

	source = frappe.get_doc("Lead", source_name)
	target = make_quotation(source_name, target_doc=target_doc)
	return _apply_customer_party(source, target)


@frappe.whitelist()
def make_quotation_from_opportunity(source_name, target_doc=None):
	from erpnext.crm.doctype.opportunity.opportunity import make_quotation

	source = frappe.get_doc("Opportunity", source_name)
	target = make_quotation(source_name, target_doc=target_doc)
	if source.get("custom_source_lead"):
		lead = frappe.get_doc("Lead", source.custom_source_lead)
		_apply_customer_party(lead, target)
	return target
