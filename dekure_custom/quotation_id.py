import json

import frappe
from frappe import _
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.custom.doctype.property_setter.property_setter import make_property_setter


FIELDNAME = "custom_quotation_id_suffix"
INSERT_AFTER = "valid_till"
MAX_NAME_LENGTH = 140


def ensure_quotation_id_suffix_field():
	"""Create the suffix field and keep it in the first Details section."""
	create_custom_fields(
		{
			"Quotation": [
				{
					"fieldname": FIELDNAME,
					"fieldtype": "Data",
					"label": "Quotation ID Suffix",
					"insert_after": INSERT_AFTER,
					"reqd": 0,
					"read_only": 0,
					"allow_on_submit": 0,
					"module": "Dekure Custom",
				}
			]
		},
		ignore_validate=True,
		update=True,
	)

	setter = frappe.db.get_value(
		"Property Setter",
		{"doc_type": "Quotation", "doctype_or_field": "DocType", "property": "field_order"},
		["name", "value"],
		as_dict=True,
	)
	if not setter or not setter.value:
		return

	try:
		field_order = json.loads(setter.value)
	except (TypeError, ValueError):
		return

	if FIELDNAME in field_order:
		return

	try:
		position = field_order.index(INSERT_AFTER) + 1
	except ValueError:
		return

	field_order.insert(position, FIELDNAME)
	make_property_setter(
		"Quotation", None, "field_order", json.dumps(field_order), "Data", for_doctype=True
	)


def update_quotation_id_with_suffix(doc, method=None):
	"""Append the exact entered suffix to a draft Quotation's generated name."""
	suffix = doc.get(FIELDNAME)
	old_suffix = doc.get_value_before_save(FIELDNAME) if not doc.is_new() else None

	if doc.docstatus != 0:
		if old_suffix != suffix:
			frappe.throw(_("Quotation ID Suffix cannot be changed after submission."))
		return

	if suffix is not None and not isinstance(suffix, str):
		suffix = str(suffix)
	if isinstance(suffix, str) and not suffix.strip():
		suffix = ""

	base_name = doc.name
	if old_suffix:
		marker = f"-{old_suffix}"
		if base_name.endswith(marker):
			base_name = base_name[: -len(marker)]
		elif suffix != old_suffix:
			frappe.throw(
				_("Cannot safely determine the original Quotation ID before changing its suffix.")
			)

	new_name = f"{base_name}-{suffix}" if suffix else base_name
	if len(new_name) > MAX_NAME_LENGTH:
		frappe.throw(_("Quotation ID with suffix cannot exceed {0} characters.").format(MAX_NAME_LENGTH))
	if new_name == doc.name:
		return

	if doc.is_new():
		doc.name = new_name
		return

	# The rename is intentionally limited to a persisted draft and still uses
	# the caller's normal write permission. ``force`` only overrides the
	# standard DocType ``allow_rename`` flag for this suffix operation.
	persisted_docstatus = frappe.db.get_value("Quotation", doc.name, "docstatus")
	if persisted_docstatus is None or int(persisted_docstatus) != 0:
		frappe.throw(_("Only Draft Quotations can have their ID suffix changed."))
	doc.check_permission("write")

	frappe.rename_doc(
		"Quotation", doc.name, new_name, force=True, show_alert=False, rebuild_search=False
	)
	doc.name = new_name
	# rename_doc updates child rows in MariaDB, while this document instance
	# still contains the old parent value. Synchronize it before save() writes
	# the existing child rows back, otherwise they become orphaned from the new
	# Quotation name and disappear after reload.
	doc.set_parent_in_children()
