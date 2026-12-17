import unittest
from types import SimpleNamespace
from unittest.mock import patch

import frappe

from dekure_custom.maintenance_visit import DekureMaintenanceVisit


class TestMaintenanceVisitSerialValidation(unittest.TestCase):
	def make_visit(self, serial_no="FIT-001", item_code="DEK/BAS/01"):
		visit = object.__new__(DekureMaintenanceVisit)
		visit.get = lambda fieldname: [
			SimpleNamespace(serial_no=serial_no, item_code=item_code)
		] if fieldname == "purposes" else None
		return visit

	def test_existing_serial_is_valid_even_when_it_has_stock_location(self):
		visit = self.make_visit()
		with patch("dekure_custom.maintenance_visit.frappe") as fake_frappe:
			fake_frappe.db.get_value.return_value = ("FIT-001", "DEK/BAS/01", None)
			visit.validate_serial_no()
		fake_frappe.db.get_value.assert_called_once_with(
			"Serial No", "FIT-001", ["serial_no", "item_code", "customer"]
		)

	def test_serial_item_mismatch_is_rejected(self):
		visit = self.make_visit()
		with patch("dekure_custom.maintenance_visit.frappe") as fake_frappe:
			fake_frappe.db.get_value.return_value = ("FIT-001", "OTHER-ITEM", None)
			fake_frappe.throw.side_effect = frappe.ValidationError
			with self.assertRaises(frappe.ValidationError):
				visit.validate_serial_no()
