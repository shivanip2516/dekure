import json
import re

import frappe
from frappe import _


COMPANY = "Dekure Instruments"
INR_ACCOUNT_NO = "070927000000206"
USD_ACCOUNT_NO = "070980600000099"
ALLOWED_ACCOUNT_NUMBERS = (INR_ACCOUNT_NO, USD_ACCOUNT_NO)
SALES_DOCTYPES = ("Quotation", "Sales Order", "Delivery Note", "Sales Invoice")
BANK_FIELD_ANCHORS = {
	"Quotation": "valid_till",
	"Sales Order": "delivery_date",
	"Delivery Note": "posting_date",
	"Sales Invoice": "due_date",
}


def _account_specs():
	return {
		INR_ACCOUNT_NO: {
			"account_name": "Yes Bank - INR",
			"branch_name": "",
			"ifsc_code": "YESB0000709",
		},
		USD_ACCOUNT_NO: {
			"account_name": "Yes Bank - USD",
			"branch_name": "BHUYANGDEV, AHMEDABAD",
			"ifsc_code": "YESB0000709",
		},
	}


def ensure_bank_accounts():
	"""Create or reuse the two display-only Bank Accounts idempotently."""
	if not frappe.db.exists("Bank", "Yes Bank"):
		frappe.get_doc({"doctype": "Bank", "bank_name": "Yes Bank"}).insert(
			ignore_permissions=True
		)

	for account_number, spec in _account_specs().items():
		name = frappe.db.get_value(
			"Bank Account", {"bank_account_no": account_number, "company": COMPANY}, "name"
		)
		if not name:
			bank_account = frappe.get_doc(
				{
					"doctype": "Bank Account",
					"account_name": spec["account_name"],
					"bank": "Yes Bank",
					"bank_account_no": account_number,
					"branch_code": "000709" if account_number == INR_ACCOUNT_NO else "",
					"company": COMPANY,
					# There is no USD Bank GL account in the installed chart.
					# Keep this display-only account out of accounting configuration.
					"is_company_account": 0 if account_number == USD_ACCOUNT_NO else 1,
				}
			)
			bank_account.insert(ignore_permissions=True)
			name = bank_account.name

		frappe.db.set_value(
			"Bank Account",
			name,
			{
				"company": COMPANY,
				"custom_ifsc_code": spec["ifsc_code"],
				"custom_branch_name": spec["branch_name"],
			},
			update_modified=False,
		)

	return {
		account_number: frappe.db.get_value(
			"Bank Account",
			{"bank_account_no": account_number, "company": COMPANY},
			"name",
		)
		for account_number in ALLOWED_ACCOUNT_NUMBERS
	}


def ensure_print_bank_account_fields():
	from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	custom_fields = {
		doctype: [
			{
				"fieldname": "custom_print_bank_account",
				"fieldtype": "Link",
				"label": "Bank Account",
				"options": "Bank Account",
				"insert_after": BANK_FIELD_ANCHORS[doctype],
				"module": "Dekure Custom",
			}
		]
		for doctype in SALES_DOCTYPES
	}
	custom_fields["Bank Account"] = [
		{
			"fieldname": "custom_ifsc_code",
			"fieldtype": "Data",
			"label": "IFSC Code",
			"insert_after": "bank_account_no",
			"module": "Dekure Custom",
		},
		{
			"fieldname": "custom_branch_name",
			"fieldtype": "Data",
			"label": "Branch Name",
			"insert_after": "custom_ifsc_code",
			"module": "Dekure Custom",
		},
	]
	create_custom_fields(
		custom_fields,
		ignore_validate=True,
		update=True,
	)

	accounts = ensure_bank_accounts()
	if accounts.get(INR_ACCOUNT_NO):
		for doctype in SALES_DOCTYPES:
			make_property_setter(
				doctype,
				"custom_print_bank_account",
				"default",
				accounts[INR_ACCOUNT_NO],
				"Data",
			)

	_ensure_print_bank_account_field_order()


def _ensure_print_bank_account_field_order():
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	for doctype in SALES_DOCTYPES:
		value = frappe.db.get_value(
			"Property Setter",
			{
				"doc_type": doctype,
				"doctype_or_field": "DocType",
				"property": "field_order",
			},
			"value",
		)
		try:
			field_order = json.loads(value) if value else []
		except (TypeError, ValueError):
			field_order = []

		if not field_order:
			field_order = [field.fieldname for field in frappe.get_meta(doctype, cached=False).fields]

		field_order = [fieldname for fieldname in field_order if fieldname != "custom_print_bank_account"]
		anchor = BANK_FIELD_ANCHORS[doctype]
		if anchor in field_order:
			field_order.insert(field_order.index(anchor) + 1, "custom_print_bank_account")
		else:
			field_order.append("custom_print_bank_account")

		make_property_setter(
			doctype,
			None,
			"field_order",
			json.dumps(field_order),
			"Data",
			for_doctype=True,
		)


def get_allowed_bank_accounts(company=None):
	filters = {
		"bank_account_no": ["in", ALLOWED_ACCOUNT_NUMBERS],
		"disabled": 0,
	}
	if company:
		filters["company"] = company
	return frappe.get_all("Bank Account", filters=filters, pluck="name")


def get_default_print_bank_account(currency=None, company=None):
	account_number = USD_ACCOUNT_NO if currency == "USD" else INR_ACCOUNT_NO
	allowed = get_allowed_bank_accounts(company)
	name = frappe.db.get_value(
		"Bank Account", {"bank_account_no": account_number, "company": company}, "name"
	)
	if name in allowed and frappe.has_permission("Bank Account", ptype="read", doc=name):
		return name

	for name in allowed:
		if frappe.has_permission("Bank Account", ptype="read", doc=name):
			return name

	return None


@frappe.whitelist()
def get_default_print_bank_account_for_currency(currency=None, company=None):
	return get_default_print_bank_account(currency, company)


def validate_print_bank_account(doc, method=None):
	selected = doc.get("custom_print_bank_account")
	allowed = get_allowed_bank_accounts(doc.get("company"))

	if selected:
		if selected not in allowed:
			frappe.throw(
				_("Only the configured Yes Bank INR or USD accounts may be selected for printing.")
			)
		frappe.has_permission("Bank Account", ptype="read", doc=selected, throw=True)
		return

	default_account = get_default_print_bank_account(doc.get("currency"), doc.get("company"))
	if default_account:
		doc.custom_print_bank_account = default_account


def get_print_bank_details(doc):
	account_name = doc.get("custom_print_bank_account") or get_default_print_bank_account(
		doc.get("currency"), doc.get("company")
	)
	if not account_name:
		return {}

	bank_account = frappe.get_cached_doc("Bank Account", account_name)
	return {
		"account_holder": bank_account.company or bank_account.account_name,
		"account_number": bank_account.bank_account_no,
		"ifsc_code": bank_account.custom_ifsc_code,
		"bank_name": bank_account.bank,
		"branch_name": bank_account.custom_branch_name,
	}


def update_dynamic_bank_print_formats():
	"""Replace known static bank blocks without changing surrounding layout."""
	dynamic_block = """{% set bank_details = get_print_bank_details(doc) %}
<b>Bank Details</b><br>
{% if bank_details.account_holder %}Name: {{ bank_details.account_holder }}<br>{% endif %}
{% if bank_details.ifsc_code %}IFSC Code: {{ bank_details.ifsc_code }}<br>{% endif %}
{% if bank_details.account_number %}Account No: {{ bank_details.account_number }}<br>{% endif %}
{% if bank_details.bank_name %}Bank: {{ bank_details.bank_name }}{% endif %}
{% if bank_details.branch_name %}<br>Branch: {{ bank_details.branch_name }}{% endif %}"""
	dynamic_company_block = """{% set bank_details = get_print_bank_details(doc) %}
<span>Company's Bank Details</span><br>
{% if bank_details.account_holder %}A/c Holder's Name : <b>{{ bank_details.account_holder }}</b><br>{% endif %}
{% if bank_details.bank_name %}Bank Name : <b>{{ bank_details.bank_name }}</b><br>{% endif %}
{% if bank_details.account_number %}A/c No. : <b>{{ bank_details.account_number }}</b><br>{% endif %}
{% if bank_details.branch_name %}Branch : <b>{{ bank_details.branch_name }}</b><br>{% endif %}
{% if bank_details.ifsc_code %}IFSC Code : <b>{{ bank_details.ifsc_code }}</b>{% endif %}"""
	dynamic_row = """<tr style="page-break-inside:avoid !important;">
<td colspan="3" style="text-align:left; vertical-align:top;">
{dynamic_block}
</td>
</tr>""".format(dynamic_block=dynamic_block)

	for print_format in frappe.get_all(
		"Print Format",
		filters={"doc_type": ["in", list(SALES_DOCTYPES)], "standard": "No", "disabled": 0},
		fields=["name", "doc_type", "format_data"],
	):
		try:
			format_data = json.loads(print_format.format_data or "[]")
			if isinstance(format_data, str):
				format_data = json.loads(format_data)
		except (TypeError, ValueError):
			continue

		changed = False
		bank_section_present = any(
			isinstance(element, dict)
			and isinstance(element.get("options"), str)
			and ("Bank Details" in element["options"] or "Company's Bank Details" in element["options"])
			for element in format_data
		)
		bank_section_added = False
		for element in format_data:
			options = element.get("options") if isinstance(element, dict) else None
			if not options:
				continue
			updated = options
			if INR_ACCOUNT_NO in options:
				updated = re.sub(
					r"(?s)<b>\s*Bank Details\s*</b><br>.*?(?=\s*</td>)",
					dynamic_block,
					updated,
					count=1,
				)
				updated = re.sub(
					r"(?s)<span>\s*Company's Bank Details\s*</span><br>.*?(?=\s*</td>)",
					dynamic_company_block,
					updated,
					count=1,
				)
			elif not bank_section_present and not bank_section_added:
				closing_table = updated.lower().rfind("</table>")
				if closing_table >= 0:
					updated = updated[:closing_table] + dynamic_row + updated[closing_table:]
					bank_section_added = True
			if updated != options:
				element["options"] = updated
				changed = True

		if changed:
			frappe.db.set_value(
				"Print Format",
				print_format.name,
				"format_data",
				json.dumps(format_data),
				update_modified=False,
			)
