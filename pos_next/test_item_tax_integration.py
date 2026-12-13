# Copyright (c) 2026, BrainWise and contributors
# For license information, please see license.txt

"""Integration tests against an installed ERPNext site, without mocks.

Run with the bench virtualenv: python test_item_tax_integration.py SITE.
The site must be disposable; ERPNext may commit test fixtures during API calls.
"""

import importlib.util
import json
import os
import sys
import unittest
import uuid

import frappe
from erpnext.stock.get_item_details import get_item_tax_template

from pos_next.api import invoices as invoice_api


spec = importlib.util.spec_from_file_location("pos_next_item_tax_under_test", os.path.join(os.path.dirname(__file__), "item_tax.py"))
item_tax = importlib.util.module_from_spec(spec)
spec.loader.exec_module(item_tax)


class TestItemTaxIntegration(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		frappe.set_user("Administrator")
		frappe.flags.in_test = True
		cls.test_run_id = uuid.uuid4().hex[:6].upper()
		if not frappe.db.exists("Warehouse Type", "Transit"):
			frappe.get_doc({"doctype": "Warehouse Type", "name": "Transit"}).insert()
		if not frappe.db.exists("UOM", "Nos"):
			frappe.get_doc({"doctype": "UOM", "uom_name": "Nos", "must_be_whole_number": 1}).insert()
		if not frappe.db.exists("Price List", "Integration Selling"):
			frappe.get_doc({"doctype": "Price List", "price_list_name": "Integration Selling", "currency": "USD", "selling": 1}).insert()
		if not frappe.db.exists("Item Group", "All Item Groups"):
			frappe.get_doc({"doctype": "Item Group", "item_group_name": "All Item Groups", "is_group": 1}).insert()
		if not frappe.db.get_value("Customer Group", {"is_group": 0}, "name"):
			root = frappe.get_doc({"doctype": "Customer Group", "customer_group_name": "All Customer Groups", "is_group": 1}).insert()
			frappe.get_doc({"doctype": "Customer Group", "customer_group_name": "Integration Customers", "parent_customer_group": root.name}).insert()
		if not frappe.db.get_value("Territory", {"is_group": 0}, "name"):
			root = frappe.get_doc({"doctype": "Territory", "territory_name": "All Territories", "is_group": 1}).insert()
			frappe.get_doc({"doctype": "Territory", "territory_name": "Integration Territory", "parent_territory": root.name}).insert()
		cls.company = frappe.get_doc({
			"doctype": "Company",
			"company_name": f"Integration Tax Company {cls.test_run_id}",
			"abbr": f"IT{cls.test_run_id[:4]}",
			"country": "United States",
			"default_currency": "USD",
		}).insert()
		frappe.get_doc({
			"doctype": "Fiscal Year", "year": f"Integration 2026 {cls.test_run_id}", "year_start_date": "2026-01-01",
			"year_end_date": "2026-12-31", "companies": [{"company": cls.company.name}],
		}).insert()
		parent = frappe.db.get_value("Account", {
			"company": cls.company.name, "account_name": "Duties and Taxes", "is_group": 1,
		}) or frappe.db.get_value("Account", {
			"company": cls.company.name, "root_type": "Liability", "is_group": 1,
		})
		cls.tax_account = frappe.get_doc({
			"doctype": "Account", "account_name": "Integration Sales Tax", "company": cls.company.name,
			"parent_account": parent, "account_type": "Tax",
		}).insert().name
		cls.category = frappe.get_doc({"doctype": "Tax Category", "title": f"Integration Exempt {cls.test_run_id}"}).insert().name
		cls.normal = cls.make_template("Integration Normal", 18)
		cls.zero = cls.make_template("Integration Zero", 0)
		cls.low = cls.make_template("Integration Low", 5)
		cls.high = cls.make_template("Integration High", 15)
		cls.item = cls.make_item("INTEGRATION-TAX-ITEM", [
			{"item_tax_template": cls.normal},
			{"item_tax_template": cls.zero, "tax_category": cls.category},
		])
		cls.range_item = cls.make_item("INTEGRATION-RANGE-ITEM", [
			{"item_tax_template": cls.low, "minimum_net_rate": 0, "maximum_net_rate": 100},
			{"item_tax_template": cls.high, "minimum_net_rate": 100.01, "maximum_net_rate": 1000},
		])
		cls.dated_item = cls.make_item("INTEGRATION-DATED-ITEM", [
			{"item_tax_template": cls.normal, "valid_from": "2026-01-01"},
			{"item_tax_template": cls.zero, "valid_from": "2026-07-01"},
		])

	@classmethod
	def tearDownClass(cls):
		frappe.db.rollback()
		frappe.clear_cache()

	@classmethod
	def make_template(cls, title, rate):
		return frappe.get_doc({
			"doctype": "Item Tax Template", "title": f"{title} {cls.test_run_id}", "company": cls.company.name,
			"taxes": [{"tax_type": cls.tax_account, "tax_rate": rate}],
		}).insert().name

	@classmethod
	def make_item(cls, code, taxes):
		return frappe.get_doc({
			"doctype": "Item", "item_code": f"{code}-{cls.test_run_id}",
			"item_name": f"{code}-{cls.test_run_id}", "item_group": "All Item Groups",
			"stock_uom": "Nos", "is_stock_item": 0, "taxes": taxes,
		}).insert().name

	def assert_tax(self, item, template, rate):
		self.assertEqual(item.get("item_tax_template"), template)
		self.assertEqual(json.loads(item.get("item_tax_rate")), {self.tax_account: rate} if rate is not None else {})

	def test_pos_normal_and_zero_category(self):
		for category, template, rate in ((None, self.normal, 18), (self.category, self.zero, 0)):
			with self.subTest(category=category):
				items = [{"item_code": self.item, "rate": 100}]
				result = item_tax.enrich_pos_items_with_tax_details(items, frappe._dict(
					company=self.company.name, tax_category=category, transaction_date="2026-04-15",
				))
				self.assertIs(result, items)
				self.assert_tax(items[0], template, rate)

	def test_invoice_uses_document_category_over_profile(self):
		invoice = frappe._dict(doctype="Sales Invoice", company=self.company.name, tax_category=self.category,
			posting_date="2026-04-15", items=[frappe._dict(item_code=self.item, rate=100)])
		self.assertIs(item_tax.apply_invoice_item_tax_details(invoice, frappe._dict(company=self.company.name)), invoice)
		self.assert_tax(invoice["items"][0], self.zero, 0)

	def test_rate_ranges_boundaries_and_cache(self):
		items = [{"item_code": self.range_item, "rate": rate} for rate in (10, 100, 100.01, 1000, 1001, 10)]
		item_tax.apply_invoice_item_tax_details(frappe._dict(company=self.company.name, items=items))
		for item, template, rate in zip(items, (self.low, self.low, self.high, self.high, None, self.low), (5, 5, 15, 15, None, 5), strict=True):
			with self.subTest(rate=item["rate"]):
				self.assert_tax(item, template, rate)

	def test_range_uses_base_currency_rate(self):
		items = [{"item_code": self.range_item, "rate": 50}, {"item_code": self.range_item, "rate": 50.01}]
		item_tax.apply_invoice_item_tax_details(frappe._dict(company=self.company.name, conversion_rate=2, items=items))
		self.assert_tax(items[0], self.low, 5)
		self.assert_tax(items[1], self.high, 15)

	def test_template_valid_from(self):
		for date, template, rate in (("2025-12-31", None, None), ("2026-06-30", self.normal, 18), ("2026-07-01", self.zero, 0)):
			with self.subTest(date=date):
				items = [{"item_code": self.dated_item, "rate": 100}]
				item_tax.apply_invoice_item_tax_details(frappe._dict(company=self.company.name, posting_date=date, items=items))
				self.assert_tax(items[0], template, rate)

	def test_out_of_range_does_not_keep_previously_selected_template(self):
		context = frappe._dict(
			company=self.company.name, item_code=self.range_item, item_tax_template=self.low,
			base_net_rate=1001, transaction_date="2026-04-15",
		)
		self.assertIsNone(get_item_tax_template(context, frappe.get_doc("Item", self.range_item)))
		items = [{"item_code": self.range_item, "rate": 1001, "item_tax_template": self.low}]
		item_tax.apply_invoice_item_tax_details(frappe._dict(company=self.company.name, items=items))
		self.assertEqual((items[0].get("item_tax_template"), json.loads(items[0].get("item_tax_rate"))), (None, {}))

	def test_new_invoice_range_before_calculating_taxes(self):
		customer_group = frappe.db.get_value("Customer Group", {"is_group": 0}, "name")
		territory = frappe.db.get_value("Territory", {"is_group": 0}, "name")
		customer = frappe.get_doc({
			"doctype": "Customer", "customer_name": "Integration Range Customer", "customer_type": "Company",
			"customer_group": customer_group, "territory": territory,
		}).insert()
		for initial_rate in (None, 0):
			with self.subTest(initial_rate=initial_rate):
				line = {"item_code": self.range_item, "qty": 2, "rate": 150}
				if initial_rate is not None:
					line.update(base_net_rate=initial_rate, net_rate=initial_rate)
				invoice = frappe.get_doc({
					"doctype": "Sales Invoice", "company": self.company.name, "customer": customer.name,
					"posting_date": "2026-04-15", "set_posting_time": 1, "currency": "USD", "conversion_rate": 1,
					"selling_price_list": "Integration Selling", "price_list_currency": "USD", "plc_conversion_rate": 1,
					"items": [line],
					"taxes": [{"charge_type": "On Net Total", "account_head": self.tax_account, "description": "Tax", "rate": 18}],
				})
				item = invoice.items[0]
				print(f"\nNew invoice before tax calculation: base_net_rate={item.base_net_rate!r}, net_rate={item.net_rate!r}", flush=True)
				self.assertEqual(item.base_net_rate, initial_rate)
				self.assertEqual(item.net_rate, initial_rate)
				item_tax.apply_invoice_item_tax_details(invoice)
				self.assert_tax(item, self.high, 15)
				invoice.insert()
				self.assert_tax(invoice.items[0], self.high, 15)
				self.assertAlmostEqual(invoice.net_total, 300, places=2)
				self.assertAlmostEqual(invoice.total_taxes_and_charges, 45, places=2)
				self.assertAlmostEqual(invoice.grand_total, 345, places=2)
				print(f"Inserted invoice: template={item.item_tax_template}, net_total={invoice.net_total}, taxes={invoice.total_taxes_and_charges}, grand_total={invoice.grand_total}", flush=True)

	def test_inserted_invoice_totals(self):
		customer_group = frappe.db.get_value("Customer Group", {"is_group": 0}, "name")
		territory = frappe.db.get_value("Territory", {"is_group": 0}, "name")
		customer = frappe.get_doc({
			"doctype": "Customer", "customer_name": "Integration Tax Customer", "customer_type": "Company",
			"customer_group": customer_group, "territory": territory,
		}).insert()
		invoice = frappe.get_doc({
			"doctype": "Sales Invoice", "company": self.company.name, "customer": customer.name,
			"posting_date": "2026-04-15", "set_posting_time": 1, "currency": "USD", "conversion_rate": 1,
			"selling_price_list": "Integration Selling", "price_list_currency": "USD", "plc_conversion_rate": 1,
			"items": [{"item_code": self.item, "qty": 2, "rate": 100}],
			"taxes": [{"charge_type": "On Net Total", "account_head": self.tax_account, "description": "Tax", "rate": 18}],
		})
		item_tax.apply_invoice_item_tax_details(invoice)
		invoice.insert()
		self.assert_tax(invoice.items[0], self.normal, 18)
		self.assertAlmostEqual(invoice.net_total, 200, places=2)
		self.assertAlmostEqual(invoice.total_taxes_and_charges, 36, places=2)
		self.assertAlmostEqual(invoice.grand_total, 236, places=2)

		zero_invoice = frappe.get_doc({
			"doctype": "Sales Invoice", "company": self.company.name, "customer": customer.name,
			"posting_date": "2026-04-15", "set_posting_time": 1, "currency": "USD", "conversion_rate": 1,
			"selling_price_list": "Integration Selling", "price_list_currency": "USD", "plc_conversion_rate": 1,
			"tax_category": self.category, "items": [{"item_code": self.item, "qty": 2, "rate": 100}],
			"taxes": [{"charge_type": "On Net Total", "account_head": self.tax_account, "description": "Tax", "rate": 18}],
		})
		item_tax.apply_invoice_item_tax_details(zero_invoice)
		zero_invoice.insert()
		self.assert_tax(zero_invoice.items[0], self.zero, 0)
		self.assertAlmostEqual(zero_invoice.net_total, 200, places=2)
		self.assertAlmostEqual(zero_invoice.total_taxes_and_charges, 0, places=2)
		self.assertAlmostEqual(zero_invoice.grand_total, 200, places=2)


class TestItemTaxDiscountAndEditIntegration(TestItemTaxIntegration):
	"""Exercises update_invoice discounts and edits on real Sales Invoices."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.test_user = f"pos-tax-{cls.test_run_id.lower()}@example.test"
		frappe.get_doc({
			"doctype": "User", "email": cls.test_user, "first_name": "POS Tax Test",
			"user_type": "System User", "send_welcome_email": 0,
			"roles": [
				{"role": "System Manager"},
				{"role": "Accounts Manager"},
				{"role": "Sales User"},
				{"role": "Stock User"},
			],
		}).insert(ignore_permissions=True)
		cls.customer = frappe.get_doc({
			"doctype": "Customer", "customer_name": f"Integration Flow Customer {cls.test_run_id}",
			"customer_type": "Company",
			"customer_group": frappe.db.get_value("Customer Group", {"is_group": 0}, "name"),
			"territory": frappe.db.get_value("Territory", {"is_group": 0}, "name"),
		}).insert().name
		warehouse_group = frappe.db.get_value("Warehouse", {"company": cls.company.name, "is_group": 1}, "name")
		if not warehouse_group:
			warehouse_group = frappe.get_doc({
				"doctype": "Warehouse", "warehouse_name": f"Integration Warehouses {cls.test_run_id}",
				"company": cls.company.name, "is_group": 1,
			}).insert().name
		cls.warehouse = frappe.get_doc({
			"doctype": "Warehouse", "warehouse_name": f"Integration Warehouse {cls.test_run_id}",
			"company": cls.company.name, "parent_warehouse": warehouse_group,
		}).insert().name
		cash_account = frappe.db.get_value("Company", cls.company.name, "default_cash_account")
		if frappe.db.exists("Mode of Payment", "Cash"):
			cash_mode = frappe.get_doc("Mode of Payment", "Cash")
		else:
			cash_mode = frappe.get_doc({"doctype": "Mode of Payment", "mode_of_payment": "Cash", "type": "Cash"})
		if not any(account.company == cls.company.name for account in cash_mode.accounts):
			cash_mode.append("accounts", {"company": cls.company.name, "default_account": cash_account})
			cash_mode.save(ignore_permissions=True)
		write_off_account = frappe.db.get_value("Company", cls.company.name, "default_expense_account")
		write_off_cost_center = frappe.db.get_value(
			"Cost Center", {"company": cls.company.name, "is_group": 0}, "name"
		)
		cls.pos_profile = frappe.get_doc({
			"doctype": "POS Profile", "name": f"Integration POS Profile {cls.test_run_id}",
			"company": cls.company.name, "warehouse": cls.warehouse, "currency": "USD",
			"selling_price_list": "Integration Selling", "customer": cls.customer,
			"write_off_account": write_off_account, "write_off_cost_center": write_off_cost_center,
			"payments": [{"mode_of_payment": "Cash", "account": cash_account, "default": 1}],
			"users": [{"user": cls.test_user}],
		}).insert(ignore_permissions=True)
		frappe.set_user(cls.test_user)
		from pos_next.api.shifts import create_opening_shift

		create_opening_shift(
			cls.pos_profile.name,
			cls.company.name,
			[{"mode_of_payment": "Cash", "opening_amount": 0}],
		)

	def line(self, rate, **fields):
		return {"item_code": self.range_item, "qty": 2, "rate": rate, "price_list_rate": rate, **fields}

	def pos_save(self, items, name=None, **fields):
		data = {
			"doctype": "Sales Invoice", "company": self.company.name, "customer": self.customer,
			"pos_profile": self.pos_profile.name,
			"posa_pos_opening_shift": frappe.db.get_value(
				"POS Opening Shift", {"user": self.test_user, "pos_profile": self.pos_profile.name, "status": "Open"}, "name"
			),
			"posting_date": "2026-04-15", "set_posting_time": 1, "currency": "USD", "conversion_rate": 1,
			"selling_price_list": "Integration Selling", "price_list_currency": "USD", "plc_conversion_rate": 1,
			"discount_amount": 0, "additional_discount_percentage": 0, "apply_discount_on": "Net Total",
			"payments": [{"mode_of_payment": "Cash", "amount": 0}],
			"items": items,
			"taxes": [{"charge_type": "On Net Total", "account_head": self.tax_account, "description": "Tax", "rate": 18}],
			**fields,
		}
		if name:
			data["name"] = name
		result = invoice_api.update_invoice(json.dumps(data, default=str))
		return frappe.get_doc("Sales Invoice", result["name"])

	def stale_lines(self, invoice, **changes):
		rows = []
		for row in invoice.items:
			data = row.as_dict()
			data.update(changes)
			rows.append(data)
		return rows

	def assert_invoice(self, invoice, template, percent, net_rate):
		expected_net = net_rate * 2
		expected_tax = expected_net * percent / 100
		for doc in (invoice, frappe.get_doc("Sales Invoice", invoice.name)):
			item = doc.items[0]
			self.assertAlmostEqual(item.net_rate, net_rate, places=2)
			self.assert_tax(item, template, percent)
			self.assertAlmostEqual(doc.net_total, expected_net, places=2)
			self.assertAlmostEqual(doc.total_taxes_and_charges, expected_tax, places=2)
			self.assertAlmostEqual(doc.grand_total, expected_net + expected_tax, places=2)
		# The submit step saves the stored draft again: the result must not drift.
		again = frappe.get_doc("Sales Invoice", invoice.name)
		again.save()
		self.assert_tax(again.items[0], template, percent)
		self.assertAlmostEqual(again.total_taxes_and_charges, expected_tax, places=2)

	def test_new_invoice_item_discounts(self):
		cases = (
			("percentage into low band", self.line(75, price_list_rate=150, discount_percentage=50), self.low, 5, 75),
			("percentage stays high", self.line(150, price_list_rate=300, discount_percentage=50), self.high, 15, 150),
			("amount into low band", self.line(90, price_list_rate=150, discount_amount=60), self.low, 5, 90),
			("amount at boundary", self.line(100, price_list_rate=150, discount_amount=50), self.low, 5, 100),
			("amount above boundary", self.line(100.01, price_list_rate=150, discount_amount=49.99), self.high, 15, 100.01),
			("discount into band", self.line(900, price_list_rate=1200, discount_percentage=25), self.high, 15, 900),
		)
		for label, line, template, percent, net_rate in cases:
			with self.subTest(label):
				self.assert_invoice(self.pos_save([line]), template, percent, net_rate)

	def test_new_invoice_additional_discounts(self):
		cases = (
			("percentage on net total", {"additional_discount_percentage": 50}, self.low, 5, 75),
			("amount on net total", {"discount_amount": 150}, self.low, 5, 75),
			("small discount stays high", {"discount_amount": 20}, self.high, 15, 140),
		)
		for label, fields, template, percent, net_rate in cases:
			with self.subTest(label):
				self.assert_invoice(self.pos_save([self.line(150)], **fields), template, percent, net_rate)

	def test_new_invoice_additional_discount_on_grand_total(self):
		invoice = self.pos_save([self.line(150)], apply_discount_on="Grand Total", additional_discount_percentage=50)
		item = invoice.items[0]
		self.assertLessEqual(item.net_rate, 100)
		self.assert_tax(item, self.low, 5)
		self.assertAlmostEqual(invoice.total_taxes_and_charges, invoice.net_total * 0.05, places=2)

	def test_edited_invoice_with_rebuilt_lines(self):
		for label, first, second, template, percent in (
			("high to low", 150, 50, self.low, 5),
			("low to high", 50, 150, self.high, 15),
			("low to no band", 50, 1001, None, 18),
			("no band to low", 1001, 50, self.low, 5),
		):
			with self.subTest(label):
				draft = self.pos_save([self.line(first)])
				edited = self.pos_save([self.line(second)], name=draft.name)
				self.assertEqual(edited.name, draft.name)
				self.assert_invoice(edited, template, percent, second)

	def test_edited_invoice_with_stale_line_values(self):
		for label, first, second, template, percent in (
			("high to low", 150, 50, self.low, 5),
			("low to high", 50, 150, self.high, 15),
			("low to no band", 50, 1001, None, 18),
			("no band to low", 1001, 50, self.low, 5),
		):
			with self.subTest(label):
				draft = self.pos_save([self.line(first)])
				lines = self.stale_lines(draft, rate=second, price_list_rate=second)
				self.assertEqual(lines[0]["net_rate"], first)
				edited = self.pos_save(lines, name=draft.name)
				self.assert_invoice(edited, template, percent, second)

	def test_edited_invoice_discount_added_and_removed(self):
		draft = self.pos_save([self.line(150)])
		self.assert_invoice(draft, self.high, 15, 150)
		for stale in (False, True):
			with self.subTest(stale=stale):
				lines = self.stale_lines(draft) if stale else [self.line(150)]
				discounted = self.pos_save(lines, name=draft.name, additional_discount_percentage=50)
				self.assert_invoice(discounted, self.low, 5, 75)
				lines = self.stale_lines(discounted) if stale else [self.line(150)]
				restored = self.pos_save(lines, name=draft.name)
				self.assert_invoice(restored, self.high, 15, 150)
				lines = self.stale_lines(restored, rate=75, discount_percentage=50) if stale else [
					self.line(75, price_list_rate=150, discount_percentage=50)
				]
				item_discount = self.pos_save(lines, name=draft.name)
				self.assert_invoice(item_discount, self.low, 5, 75)
				draft = self.pos_save([self.line(150)], name=draft.name)


if __name__ == "__main__":
	if len(sys.argv) < 2:
		raise SystemExit("Usage: python test_item_tax_integration.py [TEST ...] SITE")
	site = sys.argv.pop()
	frappe.init(site=site, sites_path="sites")
	frappe.connect()
	try:
		unittest.main(verbosity=2)
	finally:
		frappe.db.rollback()
		frappe.destroy()