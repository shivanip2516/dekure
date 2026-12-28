import unittest

from dekure_custom.maintenance_lifecycle import _tokens


class TestMaintenanceLifecycleHelpers(unittest.TestCase):
	def test_serial_tokens_normalize_multiple_formats(self):
		self.assertEqual(_tokens("A, B\nC"), {"A", "B", "C"})
		self.assertEqual(_tokens(" A \n\n B "), {"A", "B"})
		self.assertEqual(_tokens(""), set())
