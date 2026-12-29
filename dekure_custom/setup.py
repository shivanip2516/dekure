import json

import frappe


def ensure_optional_transaction_dates():
	"""Make only order date fields optional; retain other mandatory fields."""
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	for doctype, fieldname in (
		("Sales Order", "delivery_date"),
		("Sales Order Item", "delivery_date"),
		("Purchase Order", "schedule_date"),
		("Purchase Order Item", "schedule_date"),
	):
		if not frappe.db.exists("DocType", doctype):
			continue
		for property_name, value, property_type in (("reqd", 0, "Check"), ("mandatory_depends_on", "", "Data")):
			setter = make_property_setter(doctype, fieldname, property_name, value, property_type)
			setter_name = getattr(setter, "name", setter)
			if setter_name:
				frappe.db.set_value(
					"Property Setter", setter_name, "module", "Dekure Custom", update_modified=False
				)
		frappe.clear_cache(doctype=doctype)


REMARK_CONFIGS = {
	"Maintenance Schedule": {"fieldname": "custom_remarks", "section": "custom_remarks_section"},
	"Quotation": {"fieldname": "remark", "section": "custom_remarks_section"},
	"Sales Order": {"fieldname": "remark", "section": "custom_remarks_section"},
	"Sales Invoice": {"fieldname": "remarks", "section": "custom_remarks_section"},
	"Delivery Note": {"fieldname": "remark", "section": "custom_remarks_section"},
	"Purchase Order": {"fieldname": "remarks", "section": "custom_remarks_section"},
	"Purchase Invoice": {"fieldname": "remarks", "section": "custom_remarks_section"},
	"Purchase Receipt": {"fieldname": "remarks", "section": "custom_remarks_section"},
}

REMARK_ALIASES = {"remark", "remarks", "custom_remark", "custom_remarks"}


def _is_remarks_field(field):
	"""Return whether a field is an input field for document remarks."""
	if field.fieldtype in {"Section Break", "Column Break", "Tab Break"}:
		return False
	fieldname = (field.fieldname or "").lower()
	label = (field.label or "").strip().lower()
	return fieldname in REMARK_ALIASES or "remark" in fieldname or label in {"remark", "remarks"}

def _ensure_remarks_field(doctype, fieldname, section):
	meta = frappe.get_meta(doctype, cached=False)
	field = meta.get_field(fieldname)
	custom_field_name = frappe.db.get_value(
		"Custom Field", {"dt": doctype, "fieldname": fieldname}, "name"
	)

	if not field:
		custom_field_values = {
			"doctype": "Custom Field",
			"dt": doctype,
			"fieldname": fieldname,
			"fieldtype": "Text Editor",
			"label": "Remarks",
			"insert_after": section,
			"hidden": 0,
			"read_only": 0,
			"reqd": 0,
			"module": "Dekure Custom",
		}
		if custom_field_name:
			custom_field = frappe.get_doc("Custom Field", custom_field_name)
			custom_field.update(custom_field_values)
			custom_field.save(ignore_permissions=True)
		else:
			custom_field = frappe.get_doc(custom_field_values)
			custom_field.insert(ignore_permissions=True)

	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	make_property_setter(doctype, fieldname, "fieldtype", "Text Editor", "Data")
	make_property_setter(doctype, fieldname, "label", "Remarks", "Data")
	make_property_setter(doctype, fieldname, "insert_after", section, "Data")
	frappe.clear_cache(doctype=doctype)
	frappe.db.updatedb(doctype)


def ensure_maintenance_schedule_remarks_section():
	"""Provision the standalone Remarks section after Maintenance Schedule.schedules."""
	doctype = "Maintenance Schedule"
	fieldname = "custom_remarks_section"
	definition = {
		"doctype": "Custom Field",
		"dt": doctype,
		"fieldname": fieldname,
		"fieldtype": "Section Break",
		"label": "Remarks",
		"insert_after": "schedules",
		"collapsible": 0,
		"module": "Dekure Custom",
	}
	meta = frappe.get_meta(doctype, cached=False)
	field = meta.get_field(fieldname)
	custom_name = frappe.db.get_value("Custom Field", {"dt": doctype, "fieldname": fieldname}, "name")
	if not field:
		if custom_name:
			custom_field = frappe.get_doc("Custom Field", custom_name)
			custom_field.update(definition)
			custom_field.save(ignore_permissions=True, ignore_version=True)
		else:
			frappe.get_doc(definition).insert(ignore_permissions=True)
	else:
		from frappe.custom.doctype.property_setter.property_setter import make_property_setter

		for property_name, value, property_type in (
			("label", "Remarks", "Data"),
			("insert_after", "schedules", "Data"),
			("collapsible", 0, "Check"),
		):
			make_property_setter(doctype, fieldname, property_name, value, property_type)
	frappe.clear_cache(doctype=doctype)
	frappe.db.updatedb(doctype)


def _get_retained_remarks_field(doctype, configured_fieldname):
	meta = frappe.get_meta(doctype, cached=False)
	if meta.get_field(configured_fieldname):
		return meta.get_field(configured_fieldname)

	# Prefer a standard field if the configured field is absent on an older site.
	for fieldname in ("remarks", "remark", "custom_remarks", "custom_remark"):
		field = meta.get_field(fieldname)
		if field:
			return field

	return next((field for field in meta.fields if _is_remarks_field(field)), None)


def _merge_and_remove_duplicate_remarks(doctype, retained_fieldname):
	"""Consolidate custom duplicate fields and remove their metadata safely.

	Standard fields are never deleted. If one is redundant, it is hidden and
	removed from the custom field order instead. Custom fields are deleted only
	after their values have been copied into the retained field.
	"""
	meta = frappe.get_meta(doctype, cached=False)
	retained = meta.get_field(retained_fieldname)
	if not retained:
		return

	duplicates = [
		field
		for field in meta.fields
		if field.fieldname != retained_fieldname and _is_remarks_field(field)
	]
	for duplicate in duplicates:
		custom_name = frappe.db.get_value(
			"Custom Field", {"dt": doctype, "fieldname": duplicate.fieldname}, "name"
		)
		if not custom_name:
			from frappe.custom.doctype.property_setter.property_setter import make_property_setter

			make_property_setter(doctype, duplicate.fieldname, "hidden", 1, "Check")
			continue

		# Copy values before deleting the duplicate Custom Field. Text Editor can
		# store HTML, so preserve both values with an explicit separator on conflict.
		rows = frappe.get_all(
			doctype,
			fields=["name", retained_fieldname, duplicate.fieldname],
			limit_page_length=0,
		)
		for row in rows:
			old_value = row.get(duplicate.fieldname)
			current_value = row.get(retained_fieldname)
			if not old_value:
				continue
			if not current_value:
				frappe.db.set_value(
					doctype, row.name, retained_fieldname, old_value, update_modified=False
				)
			elif current_value != old_value:
				frappe.logger("dekure_custom").warning(
					"Conflicting %s remarks on %s %s; preserving both values",
					doctype,
					row.name,
					duplicate.fieldname,
				)
				frappe.db.set_value(
					doctype,
					row.name,
					retained_fieldname,
					f"{current_value}<br><br>{old_value}",
					update_modified=False,
				)

		frappe.delete_doc("Custom Field", custom_name, force=True, ignore_permissions=True)


def _remove_duplicate_remarks_from_field_order(doctype, retained_fieldname):
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	setter = frappe.db.get_value(
		"Property Setter",
		{"doc_type": doctype, "doctype_or_field": "DocType", "property": "field_order"},
		["name", "value"],
		as_dict=True,
	)
	if not setter or not setter.value:
		return

	try:
		field_order = json.loads(setter.value)
	except (TypeError, ValueError):
		return

	meta = frappe.get_meta(doctype, cached=False)
	duplicate_names = REMARK_ALIASES - {retained_fieldname}
	duplicate_names.update(
		field.fieldname
		for field in meta.fields
		if field.fieldname != retained_fieldname and _is_remarks_field(field)
	)
	cleaned = [fieldname for fieldname in field_order if fieldname not in duplicate_names]
	if cleaned != field_order:
		make_property_setter(
			doctype, None, "field_order", json.dumps(cleaned), "Data", for_doctype=True
		)


def _sync_remarks_field_orders():
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	fixture_path = frappe.get_app_path("dekure_custom", "fixtures", "property_setter.json")
	with open(fixture_path) as fixture_file:
		setters = json.load(fixture_file)

	for setter in setters:
		if (
			setter.get("property") == "field_order"
			and setter.get("doctype_or_field") == "DocType"
			and setter.get("doc_type") in REMARK_CONFIGS
		):
			make_property_setter(
				setter["doc_type"],
				None,
				"field_order",
				setter["value"],
				setter.get("property_type", "Data"),
				for_doctype=True,
			)


def ensure_remarks_customizations():
	"""Synchronize one Remarks editor per configured DocType without duplicates."""
	ensure_maintenance_schedule_remarks_section()
	for doctype, config in REMARK_CONFIGS.items():
		retained = _get_retained_remarks_field(doctype, config["fieldname"])
		if not retained:
			_ensure_remarks_field(doctype, config["fieldname"], config["section"])
			retained_fieldname = config["fieldname"]
		else:
			retained_fieldname = retained.fieldname
			_ensure_remarks_field(doctype, retained_fieldname, config["section"])
		_merge_and_remove_duplicate_remarks(doctype, retained_fieldname)
		_remove_duplicate_remarks_from_field_order(doctype, retained_fieldname)

	_sync_remarks_field_orders()
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter
	for property_name, value, property_type in (
		("hidden", 0, "Check"),
		("read_only", 0, "Check"),
		("reqd", 0, "Check"),
		("allow_on_submit", 1, "Check"),
	):
		make_property_setter(
			"Maintenance Schedule", "custom_remarks", property_name, value, property_type
		)
	for doctype in REMARK_CONFIGS:
		frappe.clear_cache(doctype=doctype)


def ensure_purchase_order_remarks_field():
	"""Backward-compatible entry point for the existing PO migration patch."""
	_ensure_remarks_field("Purchase Order", "remarks", "custom_remarks_section")


def run_after_install():
	ensure_optional_transaction_dates()
	from dekure_custom.lead_task import ensure_lead_task_fields
	from dekure_custom.overrides.lead import ensure_lead_status_editable, ensure_prospect_status_option
	from dekure_custom.bank_account import ensure_print_bank_account_fields
	from dekure_custom.purchase_references import ensure_purchase_reference_fields
	from dekure_custom.lead_customer import ensure_lead_customer_layout
	from dekure_custom.lead_customer import ensure_existing_customer_source
	from dekure_custom.lead_customer import ensure_lead_customer_dependency
	from dekure_custom.lead_customer import ensure_customer_mapping_fields
	from dekure_custom.maintenance_schedule import ensure_serial_selector_customization
	from dekure_custom.service_items import ensure_service_item_fields, ensure_maintenance_lifecycle_properties
	from dekure_custom.quotation_id import ensure_quotation_id_suffix_field

	ensure_prospect_status_option()
	ensure_lead_status_editable()
	ensure_lead_customer_layout()
	ensure_existing_customer_source()
	ensure_lead_customer_dependency()
	ensure_customer_mapping_fields()
	ensure_serial_selector_customization()
	ensure_service_item_fields()
	ensure_maintenance_lifecycle_properties()
	ensure_remarks_customizations()
	ensure_purchase_reference_fields()
	ensure_print_bank_account_fields(provision_bank_accounts=True)
	ensure_quotation_id_suffix_field()
	ensure_lead_task_fields()


def run_after_migrate():
	ensure_optional_transaction_dates()
	from dekure_custom.lead_task import ensure_lead_task_fields
	from dekure_custom.overrides.lead import ensure_lead_status_editable, ensure_prospect_status_option
	from dekure_custom.bank_account import ensure_print_bank_account_fields
	from dekure_custom.purchase_references import ensure_purchase_reference_fields
	from dekure_custom.lead_customer import ensure_lead_customer_layout
	from dekure_custom.lead_customer import ensure_existing_customer_source
	from dekure_custom.lead_customer import ensure_lead_customer_dependency
	from dekure_custom.lead_customer import ensure_customer_mapping_fields
	from dekure_custom.maintenance_schedule import ensure_serial_selector_customization
	from dekure_custom.service_items import ensure_service_item_fields, ensure_maintenance_lifecycle_properties
	from dekure_custom.quotation_id import ensure_quotation_id_suffix_field

	ensure_prospect_status_option()
	ensure_lead_status_editable()
	ensure_lead_customer_layout()
	ensure_existing_customer_source()
	ensure_lead_customer_dependency()
	ensure_customer_mapping_fields()
	ensure_serial_selector_customization()
	ensure_service_item_fields()
	ensure_maintenance_lifecycle_properties()
	ensure_remarks_customizations()
	ensure_purchase_reference_fields()
	ensure_print_bank_account_fields(provision_bank_accounts=False)
	ensure_lead_task_fields()
	ensure_quotation_id_suffix_field()
