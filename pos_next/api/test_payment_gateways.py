import unittest
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock, patch

from pos_next.api import payment_gateways


def _raise(message):
	raise ValueError(message)


def _as_namespace(value):
	return SimpleNamespace(**value) if isinstance(value, dict) else value


class TestPaymentGateways(unittest.TestCase):
	def setUp(self):
		self.translation_patch = patch.object(
			payment_gateways, "_", side_effect=lambda message: message
		)
		self.translation_patch.start()

	def tearDown(self):
		self.translation_patch.stop()

	def test_gateway_account_is_bound_to_profile_company_and_currency(self):
		profile = SimpleNamespace(company="Test Company", currency="DOP")
		rows = {
			("Payment Gateway Account", "Gateway Account", ("payment_gateway", "company", "payment_account", "currency", "payment_channel")): {
				"payment_gateway": "Card Provider",
				"company": "Test Company",
				"payment_account": "Card Clearing - TC",
				"currency": "DOP",
				"payment_channel": "Email",
			},
			("Payment Gateway", "Card Provider", ("gateway", "gateway_controller")): {
				"gateway": "Card Provider",
				"gateway_controller": "payments.controllers.test_gateway",
			},
			("Account", "Card Clearing - TC", ("company", "account_currency", "account_type", "is_group", "disabled")): {
				"company": "Test Company",
				"account_currency": "DOP",
				"account_type": "Bank",
				"is_group": 0,
				"disabled": 0,
			},
			("Mode of Payment", "Online Card", "enabled"): 1,
		}
		fake_frappe = SimpleNamespace(
			db=SimpleNamespace(
				get_value=Mock(
					side_effect=lambda *args, **kwargs: _as_namespace(rows.get(
						(
							args[0],
							args[1],
							tuple(args[2]) if isinstance(args[2], (list, tuple)) else args[2],
						)
					))
				)
			),
			get_all=Mock(return_value=[SimpleNamespace(parent="Online Card")]),
			get_installed_apps=Mock(return_value=["frappe", "erpnext", "payments"]),
			_dict=lambda **values: SimpleNamespace(**values),
			throw=_raise,
		)

		with (
			patch.object(payment_gateways, "frappe", fake_frappe),
			patch.object(payment_gateways, "_payments_app_available", return_value=True),
		):
			result = payment_gateways._get_gateway_account(profile, "Gateway Account")

		self.assertEqual(result.payment_gateway, "Card Provider")
		self.assertEqual(result.payment_account, "Card Clearing - TC")
		self.assertEqual(result.currency, "DOP")
		self.assertEqual(result.mode_of_payment, "Online Card")

	def test_gateway_account_rejects_another_company(self):
		profile = SimpleNamespace(company="Test Company", currency="DOP")
		fake_frappe = SimpleNamespace(
			db=SimpleNamespace(
				get_value=Mock(
					return_value=SimpleNamespace(
						payment_gateway="Card Provider",
						company="Other Company",
						payment_account="Card Clearing - Other",
						currency="DOP",
						payment_channel="Email",
					)
				)
			),
			throw=_raise,
		)

		with (
			patch.object(payment_gateways, "frappe", fake_frappe),
			patch.object(payment_gateways, "_payments_app_available", return_value=True),
			self.assertRaises(ValueError),
		):
			payment_gateways._get_gateway_account(profile, "Foreign Account")

	def test_gateway_account_rejects_a_currency_mismatch(self):
		profile = SimpleNamespace(company="Test Company", currency="DOP")
		rows = {
			("Payment Gateway Account", "Gateway Account"): {
				"payment_gateway": "Card Provider",
				"company": "Test Company",
				"payment_account": "Card Clearing - TC",
				"currency": "USD",
				"payment_channel": "Email",
			},
			("Payment Gateway", "Card Provider"): {
				"gateway": "Card Provider",
				"gateway_controller": "payments.controllers.test_gateway",
			},
			("Account", "Card Clearing - TC"): {
				"company": "Test Company",
				"account_currency": "USD",
				"account_type": "Bank",
				"is_group": 0,
				"disabled": 0,
			},
		}
		fake_frappe = SimpleNamespace(
			db=SimpleNamespace(
				get_value=Mock(
					side_effect=lambda *args, **kwargs: _as_namespace(rows[(args[0], args[1])])
				)
			),
			throw=_raise,
		)

		with (
			patch.object(payment_gateways, "frappe", fake_frappe),
			patch.object(payment_gateways, "_payments_app_available", return_value=True),
			self.assertRaises(ValueError),
		):
			payment_gateways._get_gateway_account(profile, "Gateway Account")

	def test_gateway_requires_a_single_enabled_mode_of_payment(self):
		fake_frappe = SimpleNamespace(
			get_all=Mock(return_value=[]),
			throw=_raise,
		)

		with (
			patch.object(payment_gateways, "frappe", fake_frappe),
			self.assertRaises(ValueError),
		):
			payment_gateways._get_gateway_mode_of_payment(
				SimpleNamespace(company="Test Company"), "Card Clearing - TC"
			)

	def test_gateway_requires_dgii_classification_when_ecf_is_installed(self):
		fake_frappe = SimpleNamespace(
			get_all=Mock(return_value=[SimpleNamespace(parent="Online Card")]),
			db=SimpleNamespace(get_value=Mock(return_value=1)),
			get_installed_apps=Mock(return_value=["frappe", "erpnext", "dgii_encf"]),
			throw=_raise,
		)

		with (
			patch.object(payment_gateways, "frappe", fake_frappe),
			patch(
				"pos_next.api.dgii_payments.get_mode_of_payment_dgii_method",
				return_value=None,
			),
			self.assertRaises(ValueError),
		):
			payment_gateways._get_gateway_mode_of_payment(
				SimpleNamespace(company="Test Company"), "Card Clearing - TC"
			)

	def test_customer_email_does_not_fall_back_to_cashier(self):
		fake_frappe = SimpleNamespace(
			db=SimpleNamespace(get_value=Mock(return_value=None)),
			throw=_raise,
		)
		invoice = SimpleNamespace(get=lambda field: None, customer="Customer")

		with patch.object(payment_gateways, "frappe", fake_frappe), self.assertRaises(ValueError):
			payment_gateways.get_pos_payment_request_recipient(invoice)

	def test_gateway_accounts_are_hidden_when_payments_is_not_installed(self):
		with (
			patch.object(payment_gateways, "_get_pos_profile", return_value=SimpleNamespace()),
			patch.object(payment_gateways, "_payments_app_available", return_value=False),
		):
			self.assertEqual(payment_gateways.get_pos_payment_gateway_accounts("POS"), [])

	def test_request_uses_erpnext_factory_and_restores_cashier_user(self):
		invoice = SimpleNamespace(
			name="POS-SINV-0001",
			docstatus=1,
			is_pos=1,
			is_return=0,
			pos_profile="POS",
			company="Test Company",
			currency="DOP",
			outstanding_amount=125,
			customer="Customer",
			get=lambda field: {
				"is_debit_note": 0,
				"contact_email": "customer@example.com",
			}.get(field),
			contact_email="customer@example.com",
			reload=Mock(),
		)
		request_values = {"grand_total": 125, "currency": "DOP", "payment_url": ""}
		payment_request = SimpleNamespace(
			name="PREQ-0001",
			status="Requested",
			grand_total=125,
			currency="DOP",
			get=lambda field: request_values.get(field),
			get_payment_url=Mock(return_value="https://gateway.example/pay/1"),
			db_set=Mock(
				side_effect=lambda field, value, **kwargs: request_values.__setitem__(field, value)
			),
			set=Mock(side_effect=lambda field, value: request_values.__setitem__(field, value)),
		)
		factory_module = ModuleType(
			"erpnext.accounts.doctype.payment_request.payment_request"
		)
		factory_module.make_payment_request = Mock(return_value=payment_request)
		fake_frappe = SimpleNamespace(
			db=SimpleNamespace(sql=Mock(), exists=Mock(return_value=True)),
			get_doc=Mock(return_value=invoice),
			get_all=Mock(return_value=[]),
			session=SimpleNamespace(user="cashier@example.com"),
			set_user=Mock(),
			throw=_raise,
		)
		profile = SimpleNamespace(company="Test Company", currency="DOP")
		gateway = SimpleNamespace(
			name="Gateway Account",
			payment_gateway="Card Provider",
			payment_account="Card Clearing - TC",
			mode_of_payment="Online Card",
		)

		with (
			patch.object(payment_gateways, "frappe", fake_frappe),
			patch.object(payment_gateways, "_get_pos_profile", return_value=profile),
			patch.object(payment_gateways, "_get_gateway_account", return_value=gateway),
			patch.dict(
				"sys.modules",
				{
					"erpnext.accounts.doctype.payment_request.payment_request": factory_module
				},
			),
		):
			result = payment_gateways.create_pos_payment_request(
				invoice.name, "Gateway Account"
			)

		factory_module.make_payment_request.assert_called_once_with(
			dt="Sales Invoice",
			dn="POS-SINV-0001",
			payment_gateway_account="Gateway Account",
			mode_of_payment="Online Card",
			recipient_id="customer@example.com",
			mute_email=1,
			submit_doc=1,
			return_doc=1,
		)
		self.assertEqual(
			[fake_frappe.set_user.call_args_list[0].args[0],
			 fake_frappe.set_user.call_args_list[1].args[0]],
			["Administrator", "cashier@example.com"],
		)
		self.assertEqual(result["payment_url"], "https://gateway.example/pay/1")
		payment_request.get_payment_url.assert_called_once_with()
		payment_request.db_set.assert_called_once_with(
			"payment_url", "https://gateway.example/pay/1", update_modified=False
		)


if __name__ == "__main__":
	unittest.main()