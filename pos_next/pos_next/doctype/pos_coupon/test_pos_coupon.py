# Copyright (c) 2021, Youssef Restom and Contributors
# See license.txt

import unittest
from unittest.mock import Mock, patch

from pos_next.pos_next.doctype.pos_coupon.pos_coupon import (
	_get_customer_coupon_usage_count,
)


class TestPOSCoupon(unittest.TestCase):
	def test_one_use_coupon_counts_sales_invoice_and_pos_invoice(self):
		def table_exists(doctype):
			return doctype in {"Sales Invoice", "POS Invoice"}

		def count(doctype, filters=None):
			counts = {"Sales Invoice": 1, "POS Invoice": 2}
			return counts[doctype]

		with (
			patch("pos_next.pos_next.doctype.pos_coupon.pos_coupon.frappe.db.table_exists") as table_exists_mock,
			patch("pos_next.pos_next.doctype.pos_coupon.pos_coupon.frappe.db.count") as count_mock,
			patch("pos_next.pos_next.doctype.pos_coupon.pos_coupon.frappe.get_meta") as get_meta_mock,
		):
			table_exists_mock.side_effect = table_exists
			count_mock.side_effect = count
			get_meta_mock.return_value = Mock(has_field=Mock(return_value=True))

			used_count = _get_customer_coupon_usage_count("Customer A", "SAVE10")

			self.assertEqual(used_count, 3)
			count_mock.assert_any_call(
				"Sales Invoice",
				filters={"customer": "Customer A", "coupon_code": "SAVE10", "docstatus": 1},
			)
			count_mock.assert_any_call(
				"POS Invoice",
				filters={"customer": "Customer A", "coupon_code": "SAVE10", "docstatus": 1},
			)

	def test_one_use_coupon_skips_doctypes_without_coupon_field(self):
		with (
			patch("pos_next.pos_next.doctype.pos_coupon.pos_coupon.frappe.db.table_exists", return_value=True),
			patch("pos_next.pos_next.doctype.pos_coupon.pos_coupon.frappe.db.count", return_value=4) as count_mock,
			patch("pos_next.pos_next.doctype.pos_coupon.pos_coupon.frappe.get_meta") as get_meta_mock,
		):
			get_meta_mock.side_effect = [
				Mock(has_field=Mock(return_value=True)),
				Mock(has_field=Mock(return_value=False)),
			]

			used_count = _get_customer_coupon_usage_count("Customer A", "SAVE10")

			self.assertEqual(used_count, 4)
			count_mock.assert_called_once_with(
				"Sales Invoice",
				filters={"customer": "Customer A", "coupon_code": "SAVE10", "docstatus": 1},
			)
