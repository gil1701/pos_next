# Copyright (c) 2026, BrainWise and contributors
# For license information, please see license.txt

import json
import unittest
from unittest.mock import Mock, patch

from frappe import _dict
from frappe.model.document import Document

from pos_next import item_tax


class TestPosItemTax(unittest.TestCase):
	def setUp(self):
		clock = patch("pos_next.item_tax.nowdate", return_value="2026-04-15")
		clock.start()
		self.addCleanup(clock.stop)

	@patch("pos_next.item_tax._item_tax_details")
	def test_enriches_items_with_erpnext_tax_details_and_profile_context(self, get_item_details):
		get_item_details.return_value = {
			"item_tax_template": "Reduced VAT - ACME",
			"item_tax_rate": '{"VAT - ACME": 5}',
		}
		items = [{"item_code": "ITEM-1", "rate": 20}]
		profile = _dict(
			company="ACME",
			tax_category="Retail",
			transaction_date="2026-04-15",
			selling_price_list="Standard Selling",
		)

		item_tax.enrich_pos_items_with_tax_details(items, profile)

		self.assertEqual(items[0]["item_tax_template"], "Reduced VAT - ACME")
		self.assertEqual(items[0]["item_tax_rate"], '{"VAT - ACME": 5}')
		item, context = get_item_details.call_args.args
		self.assertEqual(item["item_code"], "ITEM-1")
		self.assertEqual(context.tax_category, "Retail")
		self.assertEqual(context.transaction_date, "2026-04-15")
		self.assertEqual(context.company, "ACME")

	@patch("pos_next.item_tax._item_tax_details")
	def test_reuses_resolution_for_duplicate_items_in_the_same_batch(self, get_item_details):
		get_item_details.return_value = {
			"item_tax_template": None,
			"item_tax_rate": "{}",
		}
		items = [
			{"item_code": "ITEM-1", "rate": 20},
			{"item_code": "ITEM-1", "rate": 20},
		]

		item_tax.enrich_pos_items_with_tax_details(items, _dict(company="ACME"))

		get_item_details.assert_called_once()
		self.assertEqual([item["item_tax_rate"] for item in items], ["{}", "{}"])

	@patch("pos_next.item_tax._item_tax_details")
	def test_applies_invoice_details_using_invoice_context(self, get_item_details):
		get_item_details.return_value = {
			"item_tax_template": "Zero VAT - ACME",
			"item_tax_rate": '{"VAT - ACME": 0}',
		}
		invoice = _dict(
			doctype="Sales Invoice",
			company="ACME",
			tax_category="Exempt",
			posting_date="2026-04-15",
			items=[{"item_code": "ITEM-1", "qty": 2, "rate": 100}],
		)

		result = item_tax.apply_invoice_item_tax_details(invoice)

		self.assertIs(result, invoice)
		self.assertEqual(invoice["items"][0]["item_tax_template"], "Zero VAT - ACME")
		self.assertEqual(invoice["items"][0]["item_tax_rate"], '{"VAT - ACME": 0}')
		item, context = get_item_details.call_args.args
		self.assertEqual(context.tax_category, "Exempt")
		self.assertEqual(context.posting_date, "2026-04-15")

	@patch("pos_next.item_tax._item_tax_details")
	def test_does_not_share_cache_for_different_item_rates(self, get_item_details):
		get_item_details.side_effect = [
			{"item_tax_template": "Low VAT", "item_tax_rate": '{"VAT": 5}'},
			{"item_tax_template": "High VAT", "item_tax_rate": '{"VAT": 15}'},
		]
		invoice = _dict(
			doctype="Sales Invoice",
			company="ACME",
			items=[
				{"item_code": "ITEM-1", "rate": 10},
				{"item_code": "ITEM-1", "rate": 30},
			],
		)

		item_tax.apply_invoice_item_tax_details(invoice)

		self.assertEqual(get_item_details.call_count, 2)
		self.assertEqual(invoice["items"][0]["item_tax_template"], "Low VAT")
		self.assertEqual(invoice["items"][1]["item_tax_template"], "High VAT")

	@patch("pos_next.item_tax._item_tax_details")
	def test_does_not_share_cache_for_different_transaction_net_rates(self, get_item_details):
		get_item_details.return_value = {"item_tax_template": None, "item_tax_rate": "{}"}
		invoice = _dict(company="ACME", items=[
			{"item_code": "ITEM-1", "base_net_rate": 100, "net_rate": 20},
			{"item_code": "ITEM-1", "base_net_rate": 100, "net_rate": 30},
		])

		item_tax.apply_invoice_item_tax_details(invoice)

		self.assertEqual(get_item_details.call_count, 2)

	@patch("pos_next.item_tax._item_tax_details")
	def test_skips_rows_without_an_item_code(self, get_item_details):
		invoice = _dict(doctype="Sales Invoice", company="ACME", items=[{"qty": 1, "rate": 10}])

		item_tax.apply_invoice_item_tax_details(invoice)

		get_item_details.assert_not_called()

	def test_legacy_tax_map_receives_company_and_template(self):
		item = _dict(check_permission=Mock())
		with (
			patch("frappe.get_cached_doc", return_value=item),
			patch("pos_next.item_tax.get_item_tax_template", return_value="VAT"),
			patch("pos_next.item_tax._TAX_MAP_USES_DOC", False),
			patch("pos_next.item_tax._get_item_tax_map", return_value='{"VAT": 5}') as get_map,
		):
			row = {"item_code": "ITEM-1"}
			item_tax.enrich_pos_items_with_tax_details([row], _dict(company="ACME"))
		get_map.assert_called_once_with("ACME", "VAT", as_json=True)
		self.assertEqual(row["item_tax_rate"], '{"VAT": 5}')
		item.check_permission.assert_called_once_with()

	def test_erpnext_150_selector_writes_to_out_and_uses_transaction_net_rate(self):
		item = _dict(check_permission=Mock())
		rates = []

		def legacy_selector(args, item_doc, out):
			self.assertIs(item_doc, item)
			rates.append((args.get("net_rate"), args.get("base_net_rate")))
			out["item_tax_template"] = "VAT"

		with (
			patch("frappe.get_cached_doc", return_value=item),
			patch("pos_next.item_tax._TAX_TEMPLATE_REQUIRES_OUT", True),
			patch("pos_next.item_tax.get_item_tax_template", side_effect=legacy_selector),
			patch("pos_next.item_tax._TAX_MAP_USES_DOC", False),
			patch("pos_next.item_tax._get_item_tax_map", return_value='{"VAT": 5}') as get_map,
		):
			invoice = _dict(company="ACME", conversion_rate=4, items=[
				{"item_code": "ITEM-1", "base_net_rate": 100, "net_rate": 25},
				{"item_code": "ITEM-1", "base_net_rate": 80},
				{"item_code": "ITEM-1", "rate": 30},
			])
			item_tax.apply_invoice_item_tax_details(invoice)

		self.assertEqual(rates, [(25, 100), (20, 80), (30, 120)])
		self.assertEqual([row["item_tax_template"] for row in invoice["items"]], ["VAT"] * 3)
		self.assertEqual(get_map.call_count, 3)

	def test_selector_type_errors_propagate_in_both_signature_variants(self):
		item = _dict(check_permission=Mock())
		for requires_out in (False, True):
			with self.subTest(requires_out=requires_out):
				with (
					patch("frappe.get_cached_doc", return_value=item),
					patch("pos_next.item_tax._TAX_TEMPLATE_REQUIRES_OUT", requires_out),
					patch("pos_next.item_tax.get_item_tax_template", side_effect=TypeError("bad selector")),
				):
					with self.assertRaisesRegex(TypeError, "bad selector"):
						item_tax.enrich_pos_items_with_tax_details([{"item_code": "ITEM-1"}], _dict(company="ACME"))

	def test_tax_map_errors_and_item_permission_errors_propagate(self):
		item = _dict(check_permission=Mock())
		with (
			patch("frappe.get_cached_doc", return_value=item),
			patch("pos_next.item_tax.get_item_tax_template", return_value=None),
			patch("pos_next.item_tax._get_item_tax_map", side_effect=TypeError("bad map")),
		):
			with self.assertRaisesRegex(TypeError, "bad map"):
				item_tax.enrich_pos_items_with_tax_details([{"item_code": "ITEM-1"}], _dict(company="ACME"))
		item.check_permission.side_effect = PermissionError("denied")
		with patch("frappe.get_cached_doc", return_value=item):
			with self.assertRaisesRegex(PermissionError, "denied"):
				item_tax.enrich_pos_items_with_tax_details([{"item_code": "ITEM-1"}], _dict(company="ACME"))

	def test_preserves_existing_complete_item_details(self):
		row = {"item_code": "ITEM-1", "item_tax_template": None, "item_tax_rate": "{}"}
		with patch("pos_next.item_tax._item_tax_details") as resolve:
			item_tax.enrich_pos_items_with_tax_details([row], _dict(company="ACME"))
		resolve.assert_not_called()
		self.assertEqual(row["item_tax_rate"], "{}")


class TestRealErpnextTaxSelection(unittest.TestCase):
	def setUp(self):
		clock = patch("pos_next.item_tax.nowdate", return_value="2026-04-15")
		clock.start()
		self.addCleanup(clock.stop)
		self.templates = {
			"Old": (0, "ACME"),
			"Low": (0, "ACME"),
			"High": (0, "ACME"),
			"Disabled": (1, "ACME"),
			"Foreign": (0, "OTHER"),
		}
		self.item = _dict(item_group=None, check_permission=Mock(), taxes=[
			self.tax("Old", "Retail", "2025-01-01"),
			self.tax("Low", "Retail", "2026-01-01", 0, 100),
			self.tax("High", "Retail", "2026-01-01", 100.01, 1000),
			self.tax("Disabled", "Retail", "2026-02-01"),
			self.tax("Foreign", "Retail", "2026-03-01"),
		])
		self.docs = {("Item", "ITEM-1"): self.item}
		for name, rate in (("Old", 2), ("Low", 5), ("High", 15)):
			self.docs[("Item Tax Template", name)] = _dict(taxes=[_dict(tax_type="VAT", tax_rate=rate)])
		self.doc_patch = patch("frappe.get_cached_doc", side_effect=self.get_doc)
		self.value_patch = patch("frappe.get_cached_value", side_effect=self.get_value)
		self.doc_patch.start()
		self.value_patch.start()
		self.addCleanup(self.doc_patch.stop)
		self.addCleanup(self.value_patch.stop)

	def tax(self, name, category, valid_from, minimum=0, maximum=0):
		return _dict(item_tax_template=name, tax_category=category, valid_from=valid_from,
			minimum_net_rate=minimum, maximum_net_rate=maximum, parent="ITEM-1", parenttype="Item")

	def get_doc(self, doctype, name):
		return self.docs[(doctype, name)]

	def get_value(self, doctype, name, fields):
		if doctype == "Account":
			return "ACME"
		if fields == "company":
			return self.templates[name][1]
		return self.templates[name]

	def new_invoice_document(self, row, **fields):
		with (
			patch.object(Document, "_table_fieldnames", {}),
			patch.object(Document, "init_child_tables"),
			patch.object(Document, "init_valid_columns"),
		):
			item = Document({"doctype": "Sales Invoice Item", **row})
			invoice = Document({"doctype": "Sales Invoice", "company": "ACME", "tax_category": "Retail",
				"posting_date": "2026-04-15", "conversion_rate": 1, **fields})
			invoice.items = [item]
		return invoice, item

	def test_new_document_uses_rate_when_net_rates_are_uninitialized(self):
		self.item.taxes = [
			self.tax("Low", "Retail", "2026-01-01", 0, 100),
			self.tax("High", "Retail", "2026-01-01", 100.01, 1000),
		]
		for net_rate in (None, 0):
			with self.subTest(net_rate=net_rate):
				invoice, row = self.new_invoice_document({
					"item_code": "ITEM-1", "rate": 150, "base_net_rate": 0, "net_rate": net_rate,
				})
				item_tax.apply_invoice_item_tax_details(invoice)
				self.assertEqual(row.item_tax_template, "High")
				self.assertEqual(json.loads(row.item_tax_rate), {"VAT": 15})
				self.assertEqual((row.rate, row.base_net_rate, row.net_rate), (150, 0, net_rate))

	def test_new_document_fallback_respects_currency_conversion(self):
		self.item.taxes = [
			self.tax("Low", "Retail", "2026-01-01", 0, 100),
			self.tax("High", "Retail", "2026-01-01", 100.01, 1000),
		]
		invoice, row = self.new_invoice_document({
			"item_code": "ITEM-1", "rate": 75, "base_net_rate": 0, "net_rate": 0,
		}, conversion_rate=2)
		item_tax.apply_invoice_item_tax_details(invoice)
		expected = "Low" if item_tax._TAX_TEMPLATE_REQUIRES_OUT else "High"
		self.assertEqual(row.item_tax_template, expected)
		self.assertEqual(json.loads(row.item_tax_rate), {"VAT": 5 if expected == "Low" else 15})

	def test_new_document_fallback_cache_distinguishes_rates(self):
		self.item.taxes = [
			self.tax("Low", "Retail", "2026-01-01", 0, 100),
			self.tax("High", "Retail", "2026-01-01", 100.01, 1000),
		]
		invoice, first = self.new_invoice_document({
			"item_code": "ITEM-1", "rate": 75, "base_net_rate": 0, "net_rate": 0,
		})
		_, second = self.new_invoice_document({
			"item_code": "ITEM-1", "rate": 150, "base_net_rate": 0, "net_rate": 0,
		})
		invoice.items.append(second)
		item_tax.apply_invoice_item_tax_details(invoice)
		self.assertEqual((first.item_tax_template, second.item_tax_template), ("Low", "High"))
		self.assertEqual((json.loads(first.item_tax_rate), json.loads(second.item_tax_rate)),
			({"VAT": 5}, {"VAT": 15}))

	def test_new_document_keeps_zero_rate_and_existing_nonzero_net_rate(self):
		self.item.taxes = [self.tax("Low", "Retail", "2026-01-01", 0, 100)]
		for rate, net_rate in ((0, 0), (150, 60)):
			with self.subTest(rate=rate, net_rate=net_rate):
				invoice, row = self.new_invoice_document({
					"item_code": "ITEM-1", "rate": rate, "base_net_rate": 0, "net_rate": net_rate,
				})
				item_tax.apply_invoice_item_tax_details(invoice)
				self.assertEqual(row.item_tax_template, "Low")
				self.assertEqual((row.rate, row.base_net_rate, row.net_rate), (rate, 0, net_rate))

	def test_new_document_preserves_ambiguous_or_calculated_zero_net_rates(self):
		self.item.taxes = [
			self.tax("Low", "Retail", "2026-01-01", 0, 100),
			self.tax("High", "Retail", "2026-01-01", 100.01, 1000),
		]
		cases = (
			({"discount_percentage": 100}, {}),
			({"discount_amount": 10}, {}),
			({"pricing_rules": "RULE"}, {}),
			({"is_free_item": 1}, {}),
			({}, {"discount_amount": 100}),
			({}, {"additional_discount_percentage": 10}),
			({}, {"taxes": [_dict(account_head="VAT", rate=18, included_in_print_rate=1)]}),
			({}, {"is_return": 1}),
			({}, {"name": "EXISTING-INVOICE"}),
		)
		for row_fields, doc_fields in cases:
			with self.subTest(row_fields=row_fields, doc_fields=doc_fields):
				invoice, row = self.new_invoice_document({
					"item_code": "ITEM-1", "rate": 150, "base_net_rate": 0, "net_rate": 0,
					**row_fields,
				}, **doc_fields)
				item_tax.apply_invoice_item_tax_details(invoice)
				self.assertEqual(row.item_tax_template, "Low")
				self.assertEqual(json.loads(row.item_tax_rate), {"VAT": 5})
				self.assertEqual((row.rate, row.base_net_rate, row.net_rate), (150, 0, 0))

	def test_real_selector_and_map_with_rate_band(self):
		self.item.taxes = [self.tax("Low", "Retail", "2026-01-01", 50, 110)]
		invoice = _dict(company="ACME", tax_category="Retail", posting_date="2026-04-15",
			conversion_rate=1, items=[{"item_code": "ITEM-1", "net_rate": 80, "base_net_rate": 80}])

		item_tax.apply_invoice_item_tax_details(invoice)

		self.assertEqual(invoice["items"][0]["item_tax_template"], "Low")
		self.assertEqual(json.loads(invoice["items"][0]["item_tax_rate"]), {"VAT": 5})

	def test_real_selector_replaces_or_clears_previous_out_of_range_template(self):
		self.item.taxes = [
			self.tax("Low", "Retail", "2026-01-01", 0, 100),
			self.tax("High", "Retail", "2026-01-01", 100.01, 1000),
		]
		items = [
			{"item_code": "ITEM-1", "rate": rate, "item_tax_template": "Low", "item_tax_rate": '{"VAT": 5}'}
			for rate in (10, 150, 1001)
		]
		invoice = _dict(company="ACME", tax_category="Retail", posting_date="2026-04-15", items=items)

		item_tax.apply_invoice_item_tax_details(invoice)

		self.assertEqual([row["item_tax_template"] for row in items], ["Low", "High", None])
		self.assertEqual([json.loads(row["item_tax_rate"]) for row in items], [{"VAT": 5}, {"VAT": 15}, {}])

	def test_real_selector_preserves_explicit_valid_template(self):
		self.item.taxes = [
			self.tax("High", "Retail", "2026-01-01", 0, 1000),
			self.tax("Low", "Retail", "2026-01-01", 0, 1000),
		]
		row = {"item_code": "ITEM-1", "rate": 100, "item_tax_template": "Low"}
		invoice = _dict(company="ACME", tax_category="Retail", posting_date="2026-04-15", items=[row])

		item_tax.apply_invoice_item_tax_details(invoice)

		self.assertEqual(row["item_tax_template"], "Low")
		self.assertEqual(json.loads(row["item_tax_rate"]), {"VAT": 5})

	def test_real_selector_uses_version_specific_rate_currency(self):
		self.item.taxes = [self.tax("Low", "Retail", "2026-01-01", 50, 110)]
		invoice = _dict(company="ACME", tax_category="Retail", posting_date="2026-04-15",
			conversion_rate=2, items=[{"item_code": "ITEM-1", "net_rate": 100, "base_net_rate": 200}])

		item_tax.apply_invoice_item_tax_details(invoice)

		expected = "Low" if item_tax._TAX_TEMPLATE_REQUIRES_OUT else None
		self.assertEqual(invoice["items"][0]["item_tax_template"], expected)

	def test_invoice_uses_real_tax_selection_and_invoice_tax_rows(self):
		invoice = _dict(doctype="Sales Invoice", company="ACME", tax_category="Retail",
			posting_date="2026-04-15", taxes=[_dict(account_head="Other", rate=7)], items=[
				{"item_code": "ITEM-1", "base_net_rate": 100},
				{"item_code": "ITEM-1", "base_net_rate": 100.01},
			])

		item_tax.apply_invoice_item_tax_details(invoice)

		rows = invoice["items"]
		self.assertEqual([row["item_tax_template"] for row in rows], ["Low", "High"])
		other = {"Other": 7} if item_tax._TAX_MAP_USES_DOC else {}
		self.assertEqual(json.loads(rows[0]["item_tax_rate"]), {**other, "VAT": 5})
		self.assertEqual(json.loads(rows[1]["item_tax_rate"]), {**other, "VAT": 15})

	def test_selection_falls_back_to_parent_group_and_propagates_errors(self):
		self.item.taxes = []
		self.item.item_group = "Group"
		self.docs[("Item Group", "Group")] = _dict(taxes=[self.tax("Low", "Retail", "2026-01-01")], parent_item_group=None)
		row = {"item_code": "ITEM-1"}
		item_tax.enrich_pos_items_with_tax_details([row], _dict(company="ACME", tax_category="Retail", transaction_date="2026-04-15"))
		self.assertEqual(row["item_tax_template"], "Low")
		with self.assertRaises(KeyError):
			item_tax.enrich_pos_items_with_tax_details([{"item_code": "MISSING"}], _dict(company="ACME"))

	def test_date_category_and_explicit_template_selection(self):
		profile = _dict(company="ACME", tax_category="Retail", transaction_date="2025-06-01")
		row = {"item_code": "ITEM-1", "base_net_rate": 500}
		item_tax.enrich_pos_items_with_tax_details([row], profile)
		self.assertEqual(row["item_tax_template"], "Old")
		profile.transaction_date = "2026-04-15"
		row = {"item_code": "ITEM-1", "base_net_rate": 500, "item_tax_template": "High"}
		item_tax.enrich_pos_items_with_tax_details([row], profile)
		self.assertEqual(row["item_tax_template"], "High")
		profile.tax_category = "Exempt"
		row = {"item_code": "ITEM-1", "base_net_rate": 500}
		item_tax.enrich_pos_items_with_tax_details([row], profile)
		self.assertIsNone(row["item_tax_template"])
		self.assertEqual(json.loads(row["item_tax_rate"]), {})

	def test_conversion_to_base_net_rate_and_explicit_zero(self):
		invoice = _dict(company="ACME", tax_category="Retail", posting_date="2026-04-15",
			conversion_rate=2, items=[
				{"item_code": "ITEM-1", "net_rate": 60},
				{"item_code": "ITEM-1", "base_net_rate": 0, "net_rate": 60},
			])
		item_tax.apply_invoice_item_tax_details(invoice)
		self.assertEqual([row["item_tax_template"] for row in invoice["items"]], ["High", "Low"])


if __name__ == "__main__":
	unittest.main()