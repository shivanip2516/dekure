"""Maintenance Visit validation customizations."""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import escape_html

from erpnext.maintenance.doctype.maintenance_visit.maintenance_visit import (
	MaintenanceVisit,
)


class DekureMaintenanceVisit(MaintenanceVisit):
	def validate_serial_no(self):
		"""Validate references without treating a service visit as stock movement.

		Maintenance Visit records service activity only and does not represent
		physical stock movement; therefore serial stock availability validation is
		intentionally skipped for this DocType.
		"""
		for purpose in self.get("purposes") or []:
			maintained_item = purpose.get("custom_maintained_item") or purpose.get("item_code")
			serial_reference = purpose.get("custom_maintained_serial_no") or purpose.get("serial_no")
			serial_values = str(serial_reference or "").splitlines()
			for serial_no in filter(None, (value.strip() for value in serial_values)):
				serial = frappe.db.get_value(
					"Serial No", serial_no, ["serial_no", "item_code", "customer"]
				)
				if not serial:
					frappe.throw(_("Serial No {0} does not exist").format(serial_no))

				serial_name, serial_item, serial_customer = serial
				if maintained_item and serial_item != maintained_item:
					frappe.throw(
						_("Serial No {0} does not belong to Item {1}").format(
							serial_name, maintained_item
						)
					)
				if serial_customer and serial_customer != self.customer:
					frappe.msgprint(
						_("Serial No {0} was sold to Customer {1}, not {2}").format(
							frappe.bold(escape_html(serial_name)),
							frappe.bold(escape_html(serial_customer)),
							frappe.bold(escape_html(self.customer)),
						),
						title=_("Different Customer"),
						indicator="orange",
					)
