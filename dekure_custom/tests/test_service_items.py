from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import dekure_custom.service_items as service_items


class TestServiceItems(TestCase):
	def test_metadata_sync_is_idempotent(self):
		stored = {}
		saves = []

		class FakeField:
			def __init__(self, values):
				self.values = values.copy()

			def get(self, key):
				return self.values.get(key)

			def update(self, values):
				self.values.update(values)

			def save(self, **kwargs):
				saves.append(kwargs)

		def get_all(doctype, filters, **kwargs):
			key = (filters["dt"], filters["fieldname"])
			return [key] if key in stored else []

		def create_custom_fields(definitions, **kwargs):
			for doctype, fields in definitions.items():
				for field in fields:
					stored[(doctype, field["fieldname"])] = field.copy()

		fake_frappe = SimpleNamespace(
			get_all=get_all,
			get_doc=lambda doctype, name: FakeField(stored[name]),
			clear_cache=lambda **kwargs: None,
			db=SimpleNamespace(updatedb=lambda *args, **kwargs: None),
			throw=ValueError,
			_dict=lambda values: SimpleNamespace(**dict(values)),
		)

		with patch.object(service_items, "frappe", fake_frappe), patch(
			"frappe.custom.doctype.custom_field.custom_field.create_custom_fields",
			side_effect=create_custom_fields,
		):
			service_items.ensure_service_item_fields()
			service_items.ensure_service_item_fields()

		self.assertEqual(
			len(stored),
			sum(len(fields) for fields in service_items.SERVICE_FIELD_CONFIGS.values()),
		)
		self.assertFalse(saves)

	def test_service_item_validation_uses_exact_group_and_non_stock_rules(self):
		class Row(SimpleNamespace):
			def get(self, key):
				return getattr(self, key, None)

		row = Row(custom_service_item="SERVICE-001")
		fake_frappe = SimpleNamespace(
			_dict=lambda values: SimpleNamespace(**dict(values)),
			db=SimpleNamespace(
				get_value=lambda *args, **kwargs: ("SERVICE-001", "Services", 0, 0)
			),
			bold=lambda value: value,
			throw=lambda message: (_ for _ in ()).throw(ValueError(message)),
		)

		with patch.object(service_items, "frappe", fake_frappe):
			service_items._validate_service_row(row)

	def test_popup_service_items_are_deduplicated_and_formatted(self):
		self.assertEqual(
			service_items._display_service_items("Calibration, Inspection\nCalibration"),
			"Calibration, Inspection",
		)

	def test_service_rate_is_not_configured_and_service_item_is_source_controlled(self):
		self.assertNotIn("custom_service_rate", service_items.SERVICE_FIELD_CONFIGS)
		self.assertEqual(
			set(service_items.SERVICE_FIELD_CONFIGS),
			{"Maintenance Schedule Item", "Maintenance Schedule Detail", "Maintenance Visit Purpose", "Sales Invoice Item"},
		)
		self.assertTrue(
			any(
				field["fieldname"] == "custom_service_item"
				for field in service_items.SERVICE_FIELD_CONFIGS["Maintenance Schedule Detail"]
			)
		)
