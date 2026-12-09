import unittest
from unittest.mock import MagicMock, patch

import frappe

from pos_next.flow_assistant import _search_pos_products, get_flow_agents, search_pos_products


class TestPOSFlowAssistant(unittest.TestCase):
	@patch("pos_next.flow_assistant.frappe.get_all")
	@patch("pos_next.api.items.get_items")
	@patch("pos_next.flow_assistant.frappe.get_cached_doc")
	@patch("pos_next.flow_assistant.frappe.db.exists", return_value="POS Profile User Row")
	@patch(
		"pos_next.flow_assistant.frappe.db.get_value",
		return_value="Main POS",
	)
	@patch(
		"pos_next.flow_assistant.frappe.db.sql",
		return_value=[frappe._dict({"name": "Main POS"}), frappe._dict({"name": "Other POS"})],
	)
	def test_product_search_uses_active_shift_profile_without_model_input(
		self, _profiles, _shift, _exists, get_profile, get_items, get_all
	):
		get_profile.return_value = frappe._dict(
			{
				"disabled": 0,
				"warehouse": "Main Warehouse",
				"selling_price_list": "Standard Selling",
				"currency": "DOP",
			}
		)
		get_items.return_value = []
		get_all.return_value = []

		result = search_pos_products.func(search_term="goma bicicleta aro 14", ctx=MagicMock())

		self.assertEqual(result["pos_profile"], "Main POS")
		get_profile.assert_called_once_with("POS Profile", "Main POS")

	@patch("pos_next.flow_assistant.frappe.db.exists", return_value=None)
	def test_product_search_rejects_unassigned_profile(self, _exists):
		with self.assertRaises(frappe.PermissionError):
			_search_pos_products("milk", "Restricted POS Profile")

	@patch("pos_next.flow_assistant.frappe.db.get_value", return_value=None)
	@patch(
		"pos_next.flow_assistant.frappe.db.sql",
		return_value=[frappe._dict({"name": "Main POS"})],
	)
	def test_profile_resolves_to_only_assigned_profile_without_open_shift(self, _profiles, _shift):
		from pos_next.flow_assistant import _get_user_pos_profile

		self.assertEqual(_get_user_pos_profile(), "Main POS")

	@patch("pos_next.flow_assistant.frappe.db.get_value", return_value=None)
	@patch(
		"pos_next.flow_assistant.frappe.db.sql",
		return_value=[frappe._dict({"name": "POS A"}), frappe._dict({"name": "POS B"})],
	)
	def test_profile_resolution_requires_open_shift_when_user_has_multiple_profiles(
		self, _profiles, _shift
	):
		from pos_next.flow_assistant import _get_user_pos_profile

		with self.assertRaises(frappe.ValidationError):
			_get_user_pos_profile()

	@patch("pos_next.flow_assistant.frappe.db.get_value", return_value="Restricted POS Profile")
	@patch(
		"pos_next.flow_assistant.frappe.db.sql",
		return_value=[frappe._dict({"name": "Main POS"})],
	)
	def test_profile_resolution_rejects_unassigned_open_shift_profile(self, _profiles, _shift):
		from pos_next.flow_assistant import _get_user_pos_profile

		with self.assertRaises(frappe.PermissionError):
			_get_user_pos_profile()

	@patch("pos_next.flow_assistant.frappe.get_all")
	@patch("pos_next.api.items.get_items")
	@patch("pos_next.flow_assistant.frappe.get_cached_doc")
	@patch("pos_next.flow_assistant.frappe.db.exists", return_value="POS Profile User Row")
	@patch("pos_next.flow_assistant.frappe.db.get_value", return_value="Main POS")
	@patch(
		"pos_next.flow_assistant.frappe.db.sql",
		return_value=[frappe._dict({"name": "Main POS"})],
	)
	def test_product_search_returns_price_and_available_stock(
		self, _profiles, _shift, _exists, get_profile, get_items, get_all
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

		result = search_pos_products.func(search_term="milk", ctx=MagicMock())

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
		self.assertEqual(set(search_pos_products.parameters["properties"]), {"search_term"})
		self.assertIn("El español es el idioma predeterminado", agent.instructions)
		self.assertIn("solo con el término de búsqueda", agent.instructions)
		self.assertNotIn("perfil POS asignado al usuario", agent.instructions)

	@patch("pos_next.flow_assistant.frappe.db.exists", return_value=False)
	def test_agent_is_not_registered_without_flow_models(self, _exists):
		self.assertEqual(get_flow_agents(), [])