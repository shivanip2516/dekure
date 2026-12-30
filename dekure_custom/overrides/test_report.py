import unittest
from unittest.mock import Mock, patch

import frappe

from dekure_custom.overrides.report import LeadNotesReportMixin, get_lead_reportview


class BaseReport:
	def execute_module(self, filters):
		return self.result


class ExtendedReport(LeadNotesReportMixin, BaseReport):
	pass


class TestLeadActivityReport(unittest.TestCase):
	def test_report_builder_does_not_add_activity_when_not_selected(self):
		response = {"keys": ["name", "status"], "values": [["LEAD-1", "Open"], ["LEAD-2", "Lead"]]}
		with (
			patch("dekure_custom.overrides.report.frappe.conf", frappe._dict(read_from_replica=False)),
			patch("dekure_custom.overrides.report.frappe.form_dict", {"doctype": "Lead"}),
			patch("dekure_custom.overrides.report.reportview.get", return_value=response),
			patch("dekure_custom.overrides.report._latest_activity") as fetch,
			):
			result = get_lead_reportview()
		self.assertEqual(result["keys"], ["name", "status"])
		self.assertEqual(result["values"], [["LEAD-1", "Open"], ["LEAD-2", "Lead"]])
		fetch.assert_not_called()

	def test_scripted_reports_are_not_given_a_fixed_activity_column(self):
		report = ExtendedReport()
		report.name = "Lead Details"
		columns = [{"fieldname": "name"}]
		rows = [{"name": "LEAD-1", "status": "Open"}, {"name": "LEAD-2", "status": "Lead"}]
		report.result = (columns, rows, "message", {"chart": "unchanged"})
		result = report.execute_module({})
		self.assertEqual(result[0], columns)
		self.assertEqual(result[1], rows)
		self.assertEqual(result[2:], report.result[2:])

	def test_other_reports_are_unchanged(self):
		report = ExtendedReport()
		report.name = "Lead Owner Efficiency"
		report.result = ([], [])
		with patch("dekure_custom.overrides.report._latest_activity") as fetch:
			self.assertIs(report.execute_module({}), report.result)
		fetch.assert_not_called()

	def test_latest_activity_uses_the_newest_source_and_plain_text(self):
		meta = Mock()
		meta.get_field.return_value = None
		with (
			patch("dekure_custom.overrides.report.frappe.has_permission", return_value=True),
			patch("dekure_custom.overrides.report.frappe.get_meta", return_value=meta),
			patch("dekure_custom.overrides.report.frappe.get_list", return_value=["LEAD-1"]),
			patch("dekure_custom.overrides.report._doctype_exists", side_effect=lambda name: name in {"Comment", "Lead"}),
			patch(
				"dekure_custom.overrides.report.frappe.get_all",
				side_effect=[
					[
						frappe._dict(reference_name="LEAD-1", content="<p>Old</p>", creation="2026-10-18 12:00:00", name="C-1"),
					],
					[frappe._dict(name="LEAD-1", creation="2026-10-17 12:00:00")],
				],
			),
		):
			from dekure_custom.overrides.report import _latest_activity

			self.assertEqual(_latest_activity({"LEAD-1"}), {"LEAD-1": "Old"})

	def test_report_endpoint_only_adds_activity_when_selected(self):
		response = {"keys": ["name"], "values": [["LEAD-1"]]}
		with (
			patch("dekure_custom.overrides.report.frappe.conf", frappe._dict(read_from_replica=False)),
			patch("dekure_custom.overrides.report.frappe.form_dict", {"doctype": "Lead", "fields": '["name"]'}),
			patch("dekure_custom.overrides.report.reportview.get", return_value=response),
			patch("dekure_custom.overrides.report._latest_activity") as fetch,
		):
			self.assertEqual(get_lead_reportview()["keys"], ["name"])
		fetch.assert_not_called()

	def test_report_endpoint_strips_virtual_field_from_sql_and_adds_value(self):
		response = {"keys": ["name"], "values": [["LEAD-1"]]}
		form_dict = {"doctype": "Lead", "fields": '["name", "last_activity_update"]'}
		with (
			patch("dekure_custom.overrides.report.frappe.conf", frappe._dict(read_from_replica=False)),
			patch("dekure_custom.overrides.report.frappe.form_dict", form_dict),
			patch("dekure_custom.overrides.report.reportview.get", return_value=response) as report_get,
			patch("dekure_custom.overrides.report._latest_activity", return_value={"LEAD-1": "A call"}),
		):
			result = get_lead_reportview()
		self.assertEqual(result["keys"], ["name", "last_activity_update"])
		self.assertEqual(result["values"], [["LEAD-1", "A call"]])
		self.assertEqual(form_dict["fields"], '["name", "last_activity_update"]')
		self.assertEqual(report_get.call_count, 1)
