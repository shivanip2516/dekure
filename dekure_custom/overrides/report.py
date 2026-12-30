"""Small, permission-aware enrichments for the standard Lead reports."""

import json

import frappe
from frappe import _
from frappe.core.utils import html_to_plain_text
from frappe.desk import reportview
from frappe.model import get_permitted_fields
from frappe.utils import get_datetime


LAST_ACTIVITY_KEY = "last_activity_update"


def _plain_text(value):
	return html_to_plain_text(str(value or "")).strip()


def _doctype_exists(doctype):
	return bool(frappe.db.exists("DocType", doctype))


def _activity_time(value):
	try:
		return get_datetime(value or "1900-01-01 00:00:00")
	except (TypeError, ValueError, OverflowError):
		return get_datetime("1900-01-01 00:00:00")


def _is_last_activity_field(field):
	if not isinstance(field, str):
		return False
	field = field.replace("`", "").split(" as ", 1)[0].strip()
	return field.rsplit(".", 1)[-1] == "last_activity_update"


def _strip_last_activity_field():
	"""Remove the computed field from the SQL request and report whether it was selected."""
	raw_fields = frappe.form_dict.get("fields")
	if not raw_fields:
		return False, None

	parsed_fields = raw_fields
	if isinstance(raw_fields, str):
		try:
			parsed_fields = json.loads(raw_fields)
		except (TypeError, ValueError, json.JSONDecodeError):
			return False, None
	if not isinstance(parsed_fields, list):
		return False, None

	selected = any(_is_last_activity_field(field) for field in parsed_fields)
	if not selected:
		return False, None

	filtered = [field for field in parsed_fields if not _is_last_activity_field(field)]
	if isinstance(raw_fields, str):
		frappe.form_dict["fields"] = json.dumps(filtered)
	else:
		frappe.form_dict["fields"] = filtered
	return True, raw_fields


def _latest_activity(lead_names):
	"""Return one latest activity description per Lead using bulk queries."""
	if not lead_names or not frappe.has_permission("Lead", "read"):
		return {}

	lead_meta = frappe.get_meta("Lead")
	if lead_meta.get_field("notes") and lead_meta.get_field("notes").permlevel not in lead_meta.get_permlevel_access("read"):
		return {}

	readable_leads = frappe.get_list(
		"Lead", filters={"name": ["in", sorted(lead_names)]}, pluck="name", limit_page_length=0
	)
	if not readable_leads:
		return {}

	latest = {}

	def add(lead, timestamp, text, tie=""):
		text = _plain_text(text)
		if not lead or not text or lead not in readable_leads:
			return
		candidate_key = (_activity_time(timestamp), str(tie or ""))
		current = latest.get(lead)
		if not current or candidate_key > current[0]:
			latest[lead] = (candidate_key, text)

	if _doctype_exists("CRM Note") and lead_meta.get_field("notes"):
		permitted = get_permitted_fields("CRM Note", parenttype="Lead", permission_type="read")
		if "note" in permitted:
			for row in frappe.get_all(
				"CRM Note",
				filters={"parenttype": "Lead", "parentfield": "notes", "parent": ["in", readable_leads]},
				fields=["parent", "note", "added_on", "creation", "idx", "name"],
				order_by="creation desc",
			):
				add(row.parent, row.added_on or row.creation, row.note, row.name or row.idx)

	if _doctype_exists("Comment"):
		for row in frappe.get_all(
				"Comment",
				filters={"reference_doctype": "Lead", "reference_name": ["in", readable_leads]},
				fields=["reference_name", "content", "creation", "name"],
				order_by="creation desc",
			):
			add(row.reference_name, row.creation, row.content, row.name)

	if _doctype_exists("Communication") and _doctype_exists("Communication Reference"):
		refs = frappe.get_all(
			"Communication Reference",
			filters={"reference_doctype": "Lead", "reference_name": ["in", readable_leads]},
			fields=["parent", "reference_name"],
			limit_page_length=0,
		)
		communication_names = {row.parent for row in refs if row.parent}
		if communication_names:
			communications = {
				row.name: row
				for row in frappe.get_all(
					"Communication",
					filters={"name": ["in", sorted(communication_names)]},
					fields=["name", "subject", "content", "communication_date", "creation"],
					limit_page_length=0,
				)
			}
			for ref in refs:
				communication = communications.get(ref.parent)
				if communication:
					add(
						ref.reference_name,
						communication.communication_date or communication.creation,
						communication.subject or communication.content,
						communication.name,
					)

	if _doctype_exists("Version"):
		for row in frappe.get_all(
				"Version",
				filters={"ref_doctype": "Lead", "docname": ["in", readable_leads]},
				fields=["docname", "data", "creation", "name"],
				order_by="creation desc",
			):
			text = _("Lead updated")
			try:
				changed = json.loads(row.data or "{}").get("changed") or []
				fields = [change[0] for change in changed if change]
				if fields:
					text = _("Updated: {0}").format(", ".join(fields))
			except (TypeError, ValueError, json.JSONDecodeError):
				pass
			add(row.docname, row.creation, text, row.name)

	if _doctype_exists("File"):
		for row in frappe.get_all(
				"File",
				filters={"attached_to_doctype": "Lead", "attached_to_name": ["in", readable_leads]},
				fields=["attached_to_name", "file_name", "modified", "creation", "name"],
				order_by="modified desc",
			):
			add(row.attached_to_name, row.modified or row.creation, _("Attachment: {0}").format(row.file_name), row.name)

	if _doctype_exists("ToDo"):
		for row in frappe.get_all(
				"ToDo",
				filters={"reference_type": "Lead", "reference_name": ["in", readable_leads]},
				fields=["reference_name", "description", "date", "modified", "creation", "name"],
				order_by="modified desc",
			):
			add(row.reference_name, row.modified or row.creation or row.date, row.description or _("Task"), row.name)

	if _doctype_exists("Event") and _doctype_exists("Event Participants"):
		refs = frappe.get_all(
			"Event Participants",
			filters={"reference_doctype": "Lead", "reference_docname": ["in", readable_leads]},
			fields=["parent", "reference_docname"],
			limit_page_length=0,
		)
		event_names = {row.parent for row in refs if row.parent}
		if event_names:
			events = {
				row.name: row
				for row in frappe.get_all(
					"Event",
					filters={"name": ["in", sorted(event_names)]},
					fields=["name", "subject", "details", "starts_on", "modified", "creation"],
					limit_page_length=0,
				)
			}
			for ref in refs:
				event = events.get(ref.parent)
				if event:
					add(ref.reference_docname, event.modified or event.starts_on or event.creation, event.subject or event.details or _("Event"), event.name)

	if _doctype_exists("CRM Call Log"):
		for row in frappe.get_all(
				"CRM Call Log",
				filters={"reference_doctype": "Lead", "reference_docname": ["in", readable_leads]},
				fields=["reference_docname", "note", "status", "modified", "creation", "name"],
				order_by="modified desc",
			):
			add(row.reference_docname, row.modified or row.creation, row.note or row.status or _("Call"), row.name)

	for row in frappe.get_all(
			"Lead", filters={"name": ["in", readable_leads]}, fields=["name", "creation"], limit_page_length=0
		):
		add(row.name, row.creation, _("Lead created"), row.name)

	return {lead: value[1] for lead, value in latest.items()}


@frappe.whitelist()
@frappe.read_only()
def get_lead_reportview():
	"""Enrich the existing Report Builder response with latest activity."""
	if frappe.form_dict.get("doctype") != "Lead":
		frappe.throw(_("This report is only available for Leads."), frappe.PermissionError)

	include_activity, original_fields = _strip_last_activity_field()
	try:
		result = reportview.get()
	finally:
		if original_fields is not None:
			frappe.form_dict["fields"] = original_fields
	if not result or "name" not in result["keys"]:
		return result
	if not include_activity:
		return result

	name_index = result["keys"].index("name")
	activity = _latest_activity({row[name_index] for row in result["values"] if row[name_index]})
	result["keys"].append(LAST_ACTIVITY_KEY)
	for row in result["values"]:
		row.append(activity.get(row[name_index], ""))
	return result


class LeadNotesReportMixin:
	def execute_module(self, filters):
		# The computed column is supported by Report Builder's Pick Columns.  Do
		# not append it to scripted reports, where that would make it compulsory.
		return super().execute_module(filters)
