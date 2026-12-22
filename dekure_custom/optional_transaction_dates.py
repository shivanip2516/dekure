"""Make order delivery/schedule dates optional without weakening date checks."""

import frappe
from frappe import _
from frappe.utils import getdate

from erpnext.selling.doctype.sales_order.sales_order import SalesOrder
from erpnext.buying.doctype.purchase_order.purchase_order import PurchaseOrder


class OptionalSalesOrderDatesMixin:
	def validate_delivery_date(self):
		if self.order_type == "Sales" and not self.skip_delivery_note:
			delivery_dates = [row.delivery_date for row in self.get("items") if row.delivery_date]
			max_delivery_date = max(delivery_dates) if delivery_dates else None
			if max_delivery_date and not self.delivery_date:
				self.delivery_date = max_delivery_date
			elif max_delivery_date and getdate(self.delivery_date) != getdate(max_delivery_date):
				self.delivery_date = max_delivery_date

			if self.delivery_date:
				for row in self.get("items"):
					if not row.delivery_date:
						row.delivery_date = self.delivery_date
					if getdate(self.transaction_date) > getdate(row.delivery_date):
						frappe.throw(
							_("Expected Delivery Date should be after Sales Order Date"),
							indicator="orange",
							title=_("Invalid Delivery Date"),
							raise_exception=True,
						)

		self.validate_sales_mntc_quotation()


class OptionalPurchaseOrderDatesMixin:
	def validate_schedule_date(self):
		if not self.get("items"):
			return

		schedule_dates = [row.schedule_date for row in self.get("items") if row.schedule_date]
		if schedule_dates:
			self.schedule_date = min(schedule_dates)

		if not self.schedule_date:
			return

		for row in self.get("items"):
			if not row.schedule_date:
				row.schedule_date = self.schedule_date
			if (
				row.schedule_date
				and self.transaction_date
				and getdate(row.schedule_date) < getdate(self.transaction_date)
			):
				frappe.throw(
					_("Row #{idx}: {schedule_date} cannot be before {transaction_date}.").format(
						idx=row.idx,
						schedule_date=_(self.meta.get_label("schedule_date")),
						transaction_date=_(self.meta.get_label("transaction_date")),
					)
				)


class DekureSalesOrderDateMixin(OptionalSalesOrderDatesMixin, SalesOrder):
		pass


class DekurePurchaseOrderDateMixin(OptionalPurchaseOrderDatesMixin, PurchaseOrder):
		pass
