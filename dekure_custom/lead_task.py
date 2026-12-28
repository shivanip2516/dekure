"""Lead Activity task reference fields and validation."""

from __future__ import annotations

import frappe
from frappe import _


LEAD_TASK_FIELDS = [
	{
		"fieldname": "custom_reference_section",
		"fieldtype": "Section Break",
		"label": "Reference Details",
		"insert_after": "reference_name",
		"module": "Dekure Custom",
	},
	{
		"fieldname": "custom_customer_name",
		"fieldtype": "Data",
		"label": "Customer Name",
		"insert_after": "custom_reference_section",
		"read_only": 1,
		"module": "Dekure Custom",
	},
	{
		"fieldname": "custom_reference_type",
		"fieldtype": "Select",
		"label": "Reference Type",
		"options": "Prospect\nQuotation\nOpportunity",
		"insert_after": "custom_customer_name",
		"read_only": 1,
		"module": "Dekure Custom",
	},
	{
		"fieldname": "custom_reference_document",
		"fieldtype": "Dynamic Link",
		"label": "Reference Document",
		"options": "custom_reference_type",
		"insert_after": "custom_reference_type",
		"read_only": 1,
		"module": "Dekure Custom",
	},
]


def ensure_lead_task_fields():
	"""Create or synchronize the Lead task fields without duplicates."""
	from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

	for definition in LEAD_TASK_FIELDS:
		matches = frappe.get_all(
			"Custom Field",
			filters={"dt": "ToDo", "fieldname": definition["fieldname"]},
			pluck="name",
			limit_page_length=0,
		)
		if len(matches) > 1:
			frappe.throw(
				_("Duplicate Custom Fields found for ToDo.{0}: {1}").format(
					definition["fieldname"], ", ".join(matches)
				)
			)
		if not matches:
			create_custom_fields({"ToDo": [definition]}, ignore_validate=True, update=False)
			continue
		field = frappe.get_doc("Custom Field", matches[0])
		changes = {key: value for key, value in definition.items() if field.get(key) != value}
		if changes:
			field.update(changes)
			field.flags.ignore_validate = True
			field.save(ignore_permissions=True, ignore_version=True)

	frappe.db.updatedb("ToDo")
	frappe.clear_cache(doctype="ToDo")


def _reference_names(reference_type, lead_name, txt=""):
	if reference_type == "Prospect":
		rows = frappe.db.sql(
			"""
			select distinct p.name
			from `tabProspect` p
			inner join `tabProspect Lead` pl on pl.parent = p.name
			where pl.lead = %s and p.name like %s
			order by p.name
			limit 20
			""",
			(lead_name, f"%{txt or ''}%"),
			as_list=True,
		)
	elif reference_type == "Opportunity":
		rows = frappe.db.sql(
			"""
			select name
			from `tabOpportunity`
			where opportunity_from = 'Lead' and party_name = %s and name like %s
			order by name
			limit 20
			""",
			(lead_name, f"%{txt or ''}%"),
			as_list=True,
		)
	elif reference_type == "Quotation":
		opportunity_names = frappe.db.sql(
			"""
			select name from `tabOpportunity`
			where opportunity_from = 'Lead' and party_name = %s
			""",
			(lead_name,),
			as_list=True,
		)
		conditions = ["(quotation_to = 'Lead' and party_name = %s)"]
		values = [lead_name]
		if opportunity_names:
			conditions.append("opportunity in ({})".format(",".join(["%s"] * len(opportunity_names))))
			values.extend(row[0] for row in opportunity_names)
		values.append(f"%{txt or ''}%")
		rows = frappe.db.sql(
			f"""
			select name from `tabQuotation`
			where ({' or '.join(conditions)}) and name like %s
			order by name
			limit 20
			""",
			values,
			as_list=True,
		)
	else:
		return []

	return [row[0] for row in rows if frappe.has_permission(reference_type, "read", row[0])]


@frappe.whitelist()
def lead_reference_query(doctype, txt, searchfield, start, page_len, filters=None):
	filters = frappe.parse_json(filters or "{}") if isinstance(filters, str) else (filters or {})
	lead_name = filters.get("lead")
	reference_type = filters.get("reference_type") or doctype
	if not lead_name or reference_type not in {"Prospect", "Quotation", "Opportunity"}:
		return []
	return [[name, name] for name in _reference_names(reference_type, lead_name, txt)]


def _validate_reference(lead_name, reference_type, reference_document):
	if not reference_document:
		return
	if reference_type not in {"Prospect", "Quotation", "Opportunity"}:
		frappe.throw(_("Select a valid Reference Type for the Reference Document."))
	if reference_document not in _reference_names(reference_type, lead_name):
		frappe.throw(_("Reference Document {0} is not associated with Lead {1}.").format(reference_document, lead_name))


@frappe.whitelist()
def validate_lead_task_reference(lead, reference_type=None, reference_document=None):
	frappe.has_permission("Lead", "read", lead, throw=True)
	_validate_reference(lead, reference_type, reference_document)
	return True


def validate_lead_task(doc, method=None):
	if doc.doctype != "ToDo" or (
		not doc.get("custom_reference_type") and not doc.get("custom_reference_document")
	):
		return
	if doc.get("reference_type") != "Lead" or not doc.get("reference_name"):
		frappe.throw(_("Lead tasks must retain their Lead reference."))
	frappe.has_permission("Lead", "read", doc.reference_name, throw=True)
	_validate_reference(
		doc.reference_name,
		doc.custom_reference_type,
		doc.get("custom_reference_document"),
	)
