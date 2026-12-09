import unittest
from unittest.mock import MagicMock, patch

import frappe

from pos_next.flow_assistant import get_flow_agents, search_pos_products


class TestPOSFlowAssistant(unittest.TestCase):
	@patch("pos_next.flow_assistant.frappe.db.exists", return_value=None)
	def test_product_search_rejects_unassigned_profile(self, _exists):
		with self.assertRaises(frappe.PermissionError):
			search_pos_products.func(
				search_term="milk",
				pos_profile="Restricted POS Profile",
				ctx=MagicMock(),
			)

	@patch("pos_next.flow_assistant.frappe.get_all")
	@patch("pos_next.api.items.get_items")
	@patch("pos_next.flow_assistant.frappe.get_cached_doc")
	@patch("pos_next.flow_assistant.frappe.db.exists", return_value="POS Profile User Row")
	def test_product_search_returns_price_and_available_stock(
		self, _exists, get_profile, get_items, get_all
	):
		get_profile.return_value = frappe._dict(
			{
				"disabled": 0,
				"warehouse": "Main Warehouse",
				"selling_price_list": "Standard Selling",
				"currency": "DOP",
			}
		)
		get_items.return_value = [
			frappe._dict(
				{
					"item_code": "MILK-01",
					"item_name": "Fresh Milk",
					"description": "<p>Fresh milk</p>",
					"rate": 125,
					"uom": "Unit",
					"uom_prices": {"Unit": 125},
					"is_stock_item": 1,
					"actual_qty": 8,
				}
			)
		]
		get_all.return_value = [
			frappe._dict({"item_code": "MILK-01", "actual_qty": 8, "reserved_qty": 2})
		]

		result = search_pos_products.func(
			search_term="milk",
			pos_profile="Main POS",
			ctx=MagicMock(),
		)

		self.assertEqual(result["selling_price_list"], "Standard Selling")
		self.assertEqual(result["items"][0]["description"], "Fresh milk")
		self.assertEqual(result["items"][0]["price"], 125)
		self.assertEqual(result["items"][0]["available_qty"], 6)
		get_items.assert_called_once_with(
			pos_profile="Main POS",
			search_term="milk",
			start=0,
			limit=12,
			include_variants=1,
		)

	@patch("pos_next.flow_assistant.frappe.db.get_value", return_value="Standard Selling")
	@patch("pos_next.flow_assistant.frappe.db.exists", return_value=True)
	def test_agent_uses_only_screen_read_and_product_search_tools(self, _exists, _get_value):
		agent = get_flow_agents()[0]

		self.assertEqual(agent.model, "Standard Selling")
		self.assertEqual({tool.name for tool in agent.tools}, {"read_screen", "search_pos_products"})

	@patch("pos_next.flow_assistant.frappe.db.exists", return_value=False)
	def test_agent_is_not_registered_without_flow_models(self, _exists):
		self.assertEqual(get_flow_agents(), [])