import json
import re

import frappe
from frappe import _


PREFERRED_COMPANY = "Dekure Instruments"
INR_ACCOUNT_NO = "070927000000206"
USD_ACCOUNT_NO = "070980600000099"
ALLOWED_ACCOUNT_NUMBERS = (INR_ACCOUNT_NO, USD_ACCOUNT_NO)
PRINT_BANK_DOCTYPES = (
	"Quotation",
	"Sales Order",
	"Delivery Note",
	"Sales Invoice",
	"Purchase Order",
	"Purchase Receipt",
	"Purchase Invoice",
)
TARGET_BANK_PRINT_FORMATS = {
	"DI Quotation": "Quotation",
	"DI Quotation for Lead": "Quotation",
	"DI Sales Order": "Sales Order",
	"DI Sales Invoice": "Sales Invoice",
}
BANK_FIELD_ANCHORS = {
	"Quotation": "valid_till",
	"Sales Order": "delivery_date",
	"Delivery Note": "posting_date",
	"Sales Invoice": "due_date",
	"Purchase Order": "schedule_date",
	"Purchase Receipt": "posting_date",
	"Purchase Invoice": "due_date",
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


def _get_print_bank_company():
	"""Resolve the company without assuming a site-specific company name."""
	if frappe.db.exists("Company", PREFERRED_COMPANY):
		return PREFERRED_COMPANY

	companies = frappe.get_all("Company", pluck="name", order_by="name asc")
	return companies[0] if len(companies) == 1 else None


def _get_company_account(company, account_name):
	"""Return the configured leaf Bank/Cash account, never a group or guess."""
	return frappe.db.get_value(
		"Account",
		{
			"company": company,
			"account_name": account_name,
			"account_type": ["in", ["Bank", "Cash"]],
			"is_group": 0,
			"disabled": 0,
		},
		"name",
	)


def ensure_bank_accounts():
	"""Create or reuse configured print Bank Accounts idempotently.

		Bank Account creation is optional for the print-format fields. It is only
		attempted when the site has an exact, usable company GL account for the
		configured bank account. This prevents migration from creating an invalid
		company Bank Account or choosing an unrelated account.
	"""
	company = _get_print_bank_company()
	if not company:
		frappe.logger("dekure_custom").warning(
			"Skipping print Bank Account provisioning: no unambiguous company is configured."
		)
		return {}

	for account_number, spec in _account_specs().items():
		name = frappe.db.get_value(
			"Bank Account", {"bank_account_no": account_number, "company": company}, "name"
		)
		if not name:
			company_account = _get_company_account(company, spec["account_name"])
			if not company_account:
				frappe.logger("dekure_custom").warning(
					"Skipping print Bank Account %s: no matching leaf Bank/Cash account exists for %s.",
					account_number,
					company,
				)
				continue

			if not frappe.db.exists("Bank", "Yes Bank"):
				frappe.get_doc({"doctype": "Bank", "bank_name": "Yes Bank"}).insert(
					ignore_permissions=True
				)

			bank_account = frappe.get_doc(
				{
					"doctype": "Bank Account",
					"account_name": spec["account_name"],
					"bank": "Yes Bank",
					"bank_account_no": account_number,
					"branch_code": "000709" if account_number == INR_ACCOUNT_NO else "",
					"company": company,
					"account": company_account,
					"is_company_account": 1,
				}
			)
			bank_account.insert(ignore_permissions=True)
			name = bank_account.name

		frappe.db.set_value(
			"Bank Account",
			name,
			{
				"company": company,
				"custom_ifsc_code": spec["ifsc_code"],
				"custom_branch_name": spec["branch_name"],
			},
			update_modified=False,
		)

	return {
		account_number: frappe.db.get_value(
			"Bank Account",
			{"bank_account_no": account_number, "company": company},
			"name",
		)
		for account_number in ALLOWED_ACCOUNT_NUMBERS
	}


def _get_existing_print_bank_accounts():
	company = _get_print_bank_company()
	if not company:
		return {}

	return {
		account_number: frappe.db.get_value(
			"Bank Account",
			{"bank_account_no": account_number, "company": company},
			"name",
		)
		for account_number in ALLOWED_ACCOUNT_NUMBERS
	}


def ensure_print_bank_account_fields(provision_bank_accounts=True):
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
		for doctype in PRINT_BANK_DOCTYPES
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

	accounts = (
		ensure_bank_accounts()
		if provision_bank_accounts
		else _get_existing_print_bank_accounts()
	)
	if accounts.get(INR_ACCOUNT_NO):
		for doctype in PRINT_BANK_DOCTYPES:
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

	for doctype in PRINT_BANK_DOCTYPES:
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
	# ERPNext stores the SWIFT/BIC on the linked Bank master.  Keep the lookup
	# defensive for accounts whose Bank link or SWIFT value is empty.
	swift_number = bank_account.get("swift_number") or ""
	if not swift_number and bank_account.bank:
		swift_number = frappe.db.get_value("Bank", bank_account.bank, "swift_number") or ""
	return {
		"account_holder": bank_account.company or bank_account.account_name,
		"account_number": bank_account.bank_account_no,
		"ifsc_code": bank_account.custom_ifsc_code,
		"bank_name": bank_account.bank,
		"branch_name": bank_account.custom_branch_name,
		"swift_number": swift_number or "",
	}


def update_dynamic_bank_print_formats(dry_run=True):
	"""Safely update only the four approved DI bank-details blocks.

	 dry_run=True returns a report without writing Print Format records. A write
	 is performed only when the caller explicitly passes dry_run=False. The
	 function skips missing, already-dynamic, or ambiguous blocks.
	"""
	bank_block_re = re.compile(
		r"(?s)(?:<b>\s*Bank Details\s*</b>|<span>\s*Company's Bank Details\s*</span>).*?(?=\s*</td>)"
	)
	static_values = (INR_ACCOUNT_NO, USD_ACCOUNT_NO, "YESB0000709", "Yes Bank", "BHUYANGDEV")
	replacements = {
		INR_ACCOUNT_NO: "{{ get_print_bank_details(doc).account_number }}",
		USD_ACCOUNT_NO: "{{ get_print_bank_details(doc).account_number }}",
		"YESB0000709": "{{ get_print_bank_details(doc).ifsc_code }}",
		"Yes Bank": "{{ get_print_bank_details(doc).bank_name }}",
		"BHUYANGDEV": "{{ get_print_bank_details(doc).branch_name }}",
	}
	report = []
	found_names = set()

	for print_format in frappe.get_all(
		"Print Format",
		filters={
			"name": ["in", list(TARGET_BANK_PRINT_FORMATS)],
			"standard": "No",
			"disabled": 0,
		},
		fields=["name", "doc_type", "format_data"],
	):
		found_names.add(print_format.name)
		entry = {"name": print_format.name, "changed": False, "written": False}
		if TARGET_BANK_PRINT_FORMATS[print_format.name] != print_format.doc_type:
			entry["reason"] = "unexpected DocType"
			report.append(entry)
			continue

		try:
			format_data = json.loads(print_format.format_data or "[]")
			if isinstance(format_data, str):
				format_data = json.loads(format_data)
		except (TypeError, ValueError):
			entry["reason"] = "invalid format_data JSON"
			report.append(entry)
			continue

		matches = []
		for index, element in enumerate(format_data):
			options = element.get("options") if isinstance(element, dict) else None
			if not isinstance(options, str):
				continue
			for match in bank_block_re.finditer(options):
				matches.append((index, options, match))

		if len(matches) != 1:
			entry["reason"] = f"expected 1 Bank Details block, found {len(matches)}"
			report.append(entry)
			continue

		index, options, match = matches[0]
		block = match.group(0)
		if not any(value in block for value in static_values):
			entry["reason"] = "block is already dynamic or has no approved static values"
			report.append(entry)
			continue

		updated_block = block
		for static_value, dynamic_value in replacements.items():
			updated_block = updated_block.replace(static_value, dynamic_value)

		if updated_block == block:
			entry["reason"] = "no approved static values replaced"
			report.append(entry)
			continue

		format_data[index]["options"] = options[: match.start()] + updated_block + options[match.end() :]
		entry["changed"] = True
		entry["replacements"] = [value for value in static_values if value in block]
		if not dry_run:
			frappe.db.set_value(
				"Print Format",
				print_format.name,
				"format_data",
				json.dumps(format_data),
				update_modified=False,
			)
			entry["written"] = True
		report.append(entry)

	for name in sorted(set(TARGET_BANK_PRINT_FORMATS) - found_names):
		report.append({"name": name, "changed": False, "written": False, "reason": "missing"})

	return report
