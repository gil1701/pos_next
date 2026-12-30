"""Tests for e-CF buyer details in the POS receipt print format."""

import json
import re
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from jinja2 import Environment
from jinja2.utils import Namespace

from pos_next.api.dgii import (
	get_pos_invoice_ecf_qr,
	get_pos_invoice_ecf_expiry_date,
	get_pos_invoice_ecf_number,
	get_pos_invoice_issuer_tax_id,
)
from pos_next.install import _inject_receipt_ecf_details, _inject_receipt_print_title

APP_ROOT = Path(__file__).resolve().parent
RECEIPT_PATH = APP_ROOT / "pos_next" / "print_format" / "pos_next_receipt" / "pos_next_receipt.json"
RECEIPT_DETAILS_PATH = RECEIPT_PATH.with_name("ecf_details.html")
RECEIPT_ISSUER_PATH = RECEIPT_PATH.with_name("ecf_issuer.html")
RECEIPT_QR_PATH = RECEIPT_PATH.with_name("ecf_qr.html")
RECEIPT_TAXES_PATH = RECEIPT_PATH.with_name("tax_breakdown.html")
RECEIPT_ITEM_CODE_PATH = RECEIPT_PATH.with_name("item_code.html")
RECEIPT_ITEM_TAXES_PATH = RECEIPT_PATH.with_name("item_taxes.html")


def _extract_jinja_loop(html, start_marker):
	start = html.index(start_marker)
	depth = 0
	for match in re.finditer(r"{%-\s*(for|endfor)\b.*?-%}", html[start:], re.DOTALL):
		depth += 1 if match.group(1) == "for" else -1
		if depth == 0:
			return html[start : start + match.end()]
	raise ValueError(f"Unclosed Jinja loop: {start_marker}")


class TestReceiptEcfDetails(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		cls.source_html = json.loads(RECEIPT_PATH.read_text(encoding="utf-8"))["html"]
		cls.details_template = RECEIPT_DETAILS_PATH.read_text(encoding="utf-8")
		cls.issuer_template = RECEIPT_ISSUER_PATH.read_text(encoding="utf-8")
		cls.qr_template = RECEIPT_QR_PATH.read_text(encoding="utf-8")
		cls.taxes_template = RECEIPT_TAXES_PATH.read_text(encoding="utf-8")
		cls.item_code_template = RECEIPT_ITEM_CODE_PATH.read_text(encoding="utf-8")
		cls.item_taxes_template = RECEIPT_ITEM_TAXES_PATH.read_text(encoding="utf-8")
		cls.environment = Environment(autoescape=True)

	def render_details(self, **invoice_fields):
		invoice_data = {
			"customer": "Customer-1",
			"customer_name": "Walk-in Customer",
			"name": "ACC-SINV-1",
			"tax_id": "",
			"dgii_ecf_type": "",
			"dgii_encf": "",
			**invoice_fields,
		}
		invoice = SimpleNamespace(**invoice_data)
		expiry_date = invoice_fields.get("sequence_expiry_date")
		return self.environment.from_string(self.details_template).render(
			doc=invoice,
			get_pos_invoice_ecf_expiry_date=lambda invoice_name: expiry_date,
		)

	def test_sync_injects_ecf_section_in_place_of_generic_customer_line(self):
		html = _inject_receipt_ecf_details(
			self.source_html,
			self.details_template,
			self.qr_template,
			self.issuer_template,
			self.taxes_template,
			self.item_code_template,
			self.item_taxes_template,
		)

		self.assertIn("<!-- POS Next DGII issuer RNC -->", html)
		self.assertIn("<!-- POS Next DGII receipt details -->", html)
		self.assertIn("<!-- POS Next DGII receipt QR -->", html)
		self.assertIn('alt="Código QR de consulta DGII"', html)
		self.assertIn("ecf_qr.qr_data_uri", html)
		self.assertIn("<!-- POS Next tax breakdown -->", html)
		self.assertIn("Total impuestos:", html)
		self.assertNotIn("frappe.parse_json", html)
		self.assertNotIn("Desarrollado por POS Next", self.source_html)
		self.assertIn(
			"doc.total_taxes_and_charges or (doc.taxes|selectattr('tax_amount')|sum(attribute='tax_amount'))",
			html,
		)
		self.assertIn("_pos_next_credit_note = doc.is_return and (doc.dgii_ecf_type|string) == '34'", html)
		self.assertIn('format((doc.grand_total)|abs if _pos_next_credit_note else (doc.grand_total))', html)
		self.assertIn('format((item.qty)|abs if _pos_next_credit_note else (item.qty))', html)
		self.assertIn('format((payment.amount)|abs if _pos_next_credit_note else (payment.amount))', html)
		self.environment.from_string(html)
		self.assertNotIn("doc.total_taxes_and_charges > 0", html)
		self.assertNotIn("<span>Impuesto:</span>", html)
		self.assertEqual(html.count("Subtotal:"), 1)
		self.assertIn("Factura de Crédito Fiscal Electrónica", html)
		self.assertEqual(html.count("<!-- POS Next DGII receipt details -->"), 1)
		self.assertEqual(html.count("<!-- POS Next DGII receipt QR -->"), 1)
		self.assertEqual(html.count("<!-- POS Next item code -->"), 1)
		self.assertEqual(html.count("<!-- POS Next item tax -->"), 2)
		self.assertIn("<!-- POS Next item tax total -->", html)
		self.assertIn("<!-- POS Next print title -->", html)
		self.assertIn("document.title = filename", html)
		self.assertIn("border-top: 2px solid #000", html)
		self.assertNotIn("display: grid", html)
		self.assertIn(".row.item-details > span:nth-child(2)", html)
		self.assertIn(".row.subtotal-row .subtotal-item-tax", html)
		self.assertIn("text-align: center", html)
		self.assertIn("/* POS Next aligned receipt columns */", html)
		self.assertIn(".item-details > span:nth-child(2)", html)
		self.assertIn(".row.item-details > span:nth-child(2),", html)
		self.assertIn(".row.subtotal-row .subtotal-item-tax { width: 29%; text-align: center;", html)
		self.assertIn('style="display: table; table-layout: fixed; width: 100%;"', html)
		self.assertNotIn("Desarrollado por POS Next", html)
		self.assertLess(
			html.index("<!-- POS Next item code -->"),
			html.index('<div class="row item-details" style='),
		)
		self.assertLess(html.index("<!-- POS Next DGII issuer RNC -->"), html.index("<!-- POS Next DGII receipt details -->"))
		self.assertGreater(
			html.index("<!-- POS Next DGII receipt QR -->"),
			html.index("¡Gracias por su preferencia!"),
		)
		self.assertEqual(
			_inject_receipt_ecf_details(
				html,
				self.details_template,
				self.qr_template,
				self.issuer_template,
				self.taxes_template,
				self.item_code_template,
				self.item_taxes_template,
			),
			html,
		)

	def test_print_title_uses_ecf_number_and_falls_back_to_invoice_name(self):
		html = _inject_receipt_print_title("<main>receipt</main>")
		template_source = html.split("<!-- POS Next print title -->", 1)[1]
		template_source = template_source.split("<main>", 1)[0]
		template = self.environment.from_string(template_source)

		ecf_rendered = template.render(
			doc=SimpleNamespace(
				dgii_encf="E320000000061",
				dgii_generated_encf="",
				encf="",
				name="ACC-SINV-2026-00012",
			)
		)
		fallback_rendered = template.render(
			doc=SimpleNamespace(
				dgii_encf="",
				dgii_generated_encf="",
				encf="",
				name="ACC-SINV-2026-00012",
			)
		)

		self.assertIn('data-filename="E320000000061"', ecf_rendered)
		self.assertIn('data-filename="ACC-SINV-2026-00012"', fallback_rendered)

	def test_tax_template_groups_amounts_by_description_and_rate(self):
		template = self.environment.from_string(self.taxes_template)
		rendered = template.render(
			doc=SimpleNamespace(
				grand_total=141.5,
				total_taxes_and_charges=41.5,
				taxes=[
					{
						"description": "ITBIS",
						"account_head": "ITBIS - C",
						"rate": 18,
						"charge_type": "On Net Total",
						"tax_amount": 18,
					},
					{
						"description": "ITBIS",
						"account_head": "ITBIS - C",
						"rate": 18,
						"charge_type": "On Net Total",
						"tax_amount": 5,
					},
					{
						"description": "Selectivo al consumo",
						"account_head": "ISC - C",
						"rate": 18.5,
						"charge_type": "On Net Total",
						"tax_amount": 18.5,
					},
				],
			),
			currency_symbol="$",
			_pos_next_item_tax_total=SimpleNamespace(amount=41.5),
			json=json,
		)

		self.assertIn("ITBIS @ (18%):", rendered)
		self.assertIn("$ 23.00", rendered)
		self.assertIn("Selectivo al consumo @ (18.5%):", rendered)
		self.assertIn("$ 18.50", rendered)
		self.assertIn("Total impuestos:", rendered)
		self.assertIn("$ 41.50", rendered)
		self.assertIn("Subtotal:", rendered)
		self.assertIn("$ 100.00", rendered)
		self.assertEqual(rendered.count("ITBIS @ (18%):"), 1)
		self.assertIn('class="row subtotal-row" style="font-size: 11px; font-weight: bold;', rendered)
		self.assertRegex(
			rendered,
			r'(?s)class="subtotal-label">Subtotal:.*?class="subtotal-item-tax">\$ 41\.50.*?class="subtotal-amount">\$ 100\.00',
		)
		self.assertNotIn("padding-left: 8px", rendered)

	def test_tax_template_splits_item_wise_tax_details_by_rate(self):
		rendered = self.environment.from_string(self.taxes_template).render(
			doc=SimpleNamespace(
				is_return=False,
				dgii_ecf_type="",
				grand_total=8568,
				total_taxes_and_charges=1268,
				taxes=[
					{
						"description": "ITBIS @ 16.0",
						"account_head": "ITBIS - C",
						"rate": 16,
						"charge_type": "On Net Total",
						"tax_amount": 1268,
						"item_wise_tax_detail": json.dumps(
							{"item-16": [16, 368], "item-18": [18, 900]}
						),
					}
				],
				items=[
					{"name": "item-16", "item_code": "SKU-16", "item_tax_rate": '{"ITBIS - C": 16}'},
					{"name": "item-18", "item_code": "SKU-18", "item_tax_rate": '{"ITBIS - C": 18}'},
				],
			),
			currency_symbol="$",
			_pos_next_item_tax_total=SimpleNamespace(amount=1268),
			json=json,
		)

		self.assertRegex(rendered, r"ITBIS @ \(16%\):</span>\s*<span>\$ 368\.00")
		self.assertRegex(rendered, r"ITBIS @ \(18%\):</span>\s*<span>\$ 900\.00")
		self.assertEqual(rendered.count("ITBIS @ (16%):"), 1)
		self.assertEqual(rendered.count("ITBIS @ (18%):"), 1)
		self.assertNotIn("ITBIS @ 16.0", rendered)
		self.assertRegex(rendered, r"Total impuestos:</span>\s*<span>\$ 1,268\.00")

	def test_tax_template_uses_item_rates_when_item_wise_details_are_missing(self):
		rendered = self.environment.from_string(self.taxes_template).render(
			doc=SimpleNamespace(
				is_return=False,
				dgii_ecf_type="",
				grand_total=8568,
				total_taxes_and_charges=1268,
				taxes=[
					{
						"description": "ITBIS @ 16.0",
						"account_head": "ITBIS - C",
						"rate": 16,
						"charge_type": "On Net Total",
						"tax_amount": 1268,
					}
				],
				items=[
					{"name": "item-16", "item_code": "SKU-16", "amount": 2300, "item_tax_rate": '{"ITBIS - C": 16}'},
					{"name": "item-18", "item_code": "SKU-18", "amount": 5000, "item_tax_rate": '{"ITBIS - C": 18}'},
				],
			),
			currency_symbol="$",
			_pos_next_item_tax_total=SimpleNamespace(amount=1268),
			json=json,
		)

		self.assertRegex(rendered, r"ITBIS @ \(16%\):</span>\s*<span>\$ 368\.00")
		self.assertRegex(rendered, r"ITBIS @ \(18%\):</span>\s*<span>\$ 900\.00")
		self.assertNotIn("ITBIS @ 16.0", rendered)

	def test_tax_template_replaces_stale_percentage_in_description(self):
		rendered = self.environment.from_string(self.taxes_template).render(
			doc=SimpleNamespace(
				is_return=False,
				dgii_ecf_type="",
				grand_total=8350,
				total_taxes_and_charges=850,
				taxes=[
					{
						"description": "ITBIS 18%",
						"account_head": "ITBIS - OPSO",
						"rate": 18,
						"charge_type": "On Net Total",
						"tax_amount": 850,
					}
				],
				items=[
					{
						"name": "item-0",
						"item_code": "PROD-0",
						"amount": 2500,
						"item_tax_rate": '{"ITBIS - OPSO": 0}',
					},
					{
						"name": "item-18",
						"item_code": "PROD-18",
						"amount": 2500,
						"item_tax_rate": '{"ITBIS - OPSO": 18}',
					},
					{
						"name": "item-16",
						"item_code": "PROD-16",
						"amount": 2500,
						"item_tax_rate": '{"ITBIS - OPSO": 16}',
					},
				],
			),
			currency_symbol="RD$",
			_pos_next_item_tax_total=SimpleNamespace(amount=850),
			json=json,
		)

		self.assertRegex(rendered, r"ITBIS @ \(18%\):</span>\s*<span>RD\$ 450\.00")
		self.assertRegex(rendered, r"ITBIS @ \(16%\):</span>\s*<span>RD\$ 400\.00")
		self.assertNotIn("ITBIS 18%:", rendered)

	def test_tax_label_does_not_duplicate_at_sign(self):
		rendered = self.environment.from_string(self.taxes_template).render(
			doc=SimpleNamespace(
				is_return=False,
				dgii_ecf_type="",
				grand_total=118,
				total_taxes_and_charges=18,
				taxes=[
					{
						"description": "ITBIS @",
						"account_head": "ITBIS - C",
						"rate": 18,
						"charge_type": "On Net Total",
						"tax_amount": 18,
					}
				],
			),
			currency_symbol="$",
			_pos_next_item_tax_total=SimpleNamespace(amount=18),
			json=json,
		)

		self.assertIn("ITBIS @ (18%):", rendered)
		self.assertNotIn("ITBIS @ @", rendered)

	def test_receipt_prints_discount_total_for_all_item_units(self):
		html = _inject_receipt_ecf_details(
			self.source_html,
			self.details_template,
			self.qr_template,
			self.issuer_template,
			self.taxes_template,
			self.item_code_template,
			self.item_taxes_template,
		)
		match = re.search(
			r'<div class="row discount-line">.*?currency_symbol }} ({{.*?}})</span>',
			html,
			re.DOTALL,
		)
		self.assertIsNotNone(match)
		template = self.environment.from_string(match.group(1))

		self.assertEqual(
			template.render(
				item=SimpleNamespace(qty=2, discount_amount=50), _pos_next_credit_note=False
			),
			"100.00",
		)
		self.assertEqual(
			template.render(
				item=SimpleNamespace(qty=-2, discount_amount=-50), _pos_next_credit_note=True
			),
			"100.00",
		)

	def test_receipt_uses_effective_rate_unless_an_item_discount_is_present(self):
		html = _inject_receipt_ecf_details(
			self.source_html,
			self.details_template,
			self.qr_template,
			self.issuer_template,
			self.taxes_template,
			self.item_code_template,
			self.item_taxes_template,
		)
		item_template = self.environment.from_string(
			_extract_jinja_loop(html, "{%- for item in doc.items -%}")
		)

		regular_item = SimpleNamespace(
			qty=2,
			item_name="Changed-price item",
			item_code="SKU-1",
			price_list_rate=1500,
			rate=200000,
			discount_amount=0,
			discount_percentage=0,
			is_free_item=0,
			serial_no=None,
		)
		regular_receipt = item_template.render(
			doc=SimpleNamespace(items=[regular_item], taxes=[]),
			currency_symbol="$",
			_pos_next_credit_note=False,
			_pos_next_item_tax_total=Namespace(amount=0),
		)
		self.assertIn("$ 200,000.00", regular_receipt)
		self.assertIn("$ 400,000.00", regular_receipt)
		self.assertNotIn("$ 1,500.00", regular_receipt)

		discounted_item = SimpleNamespace(
			**{
				**vars(regular_item),
				"rate": 1450,
				"discount_amount": 50,
				"discount_percentage": 3.33,
			}
		)
		discounted_receipt = item_template.render(
			doc=SimpleNamespace(items=[discounted_item], taxes=[]),
			currency_symbol="$",
			_pos_next_credit_note=False,
			_pos_next_item_tax_total=Namespace(amount=0),
		)
		self.assertIn("$ 1,500.00", discounted_receipt)
		self.assertIn("$ 3,000.00", discounted_receipt)
		self.assertIn("$ 100.00", discounted_receipt)

	def test_receipt_shows_item_tax_between_rate_and_line_total(self):
		html = _inject_receipt_ecf_details(
			self.source_html,
			self.details_template,
			self.qr_template,
			self.issuer_template,
			self.taxes_template,
			self.item_code_template,
			self.item_taxes_template,
		)
		item_template = self.environment.from_string(
			_extract_jinja_loop(html, "{%- for item in doc.items -%}")
		)
		item = SimpleNamespace(
			name="row-1",
			item_code="SKU-1",
			item_name="Taxed item",
			qty=1,
			amount=2300,
			rate=2300,
			price_list_rate=2300,
			item_tax_rate="{}",
			discount_amount=0,
			discount_percentage=0,
			is_free_item=0,
			serial_no=None,
		)
		tax = SimpleNamespace(
			account_head="ITBIS - C",
			item_wise_tax_detail=json.dumps({"SKU-1": [16, 368]}),
			tax_amount=368,
			tax_amount_after_discount_amount=368,
		)
		item_tax_total = Namespace(amount=0)
		rendered = item_template.render(
			doc=SimpleNamespace(items=[item], taxes=[tax]),
			currency_symbol="$",
			_pos_next_credit_note=False,
			_pos_next_item_tax_total=item_tax_total,
			json=json,
		)

		self.assertIn('class="pos-next-item-tax">$ 368.00', rendered)
		self.assertLess(rendered.index("1 × $ 2,300.00"), rendered.index("class=\"pos-next-item-tax\""))
		self.assertLess(rendered.index("class=\"pos-next-item-tax\""), rendered.rfind("$ 2,300.00"))
		self.assertAlmostEqual(item_tax_total.amount, 368)

	def test_credit_note_prints_positive_itbis_and_other_taxes_when_aggregate_is_zero(self):
		template = self.environment.from_string(self.taxes_template)
		rendered = template.render(
			doc=SimpleNamespace(
				is_return=1,
				dgii_ecf_type="34",
				grand_total=-1593,
				total_taxes_and_charges=0,
				taxes=[
					{
						"description": "ITBIS",
						"account_head": "ITBIS - C",
						"rate": 18,
						"charge_type": "On Net Total",
						"tax_amount": -243,
					},
					{
						"description": "Selectivo al consumo",
						"account_head": "ISC - C",
						"rate": 10,
						"charge_type": "On Net Total",
						"tax_amount": -50,
					},
				],
			),
			currency_symbol="$",
			_pos_next_item_tax_total=SimpleNamespace(amount=293),
			json=json,
		)

		self.assertIn("ITBIS @ (18%):", rendered)
		self.assertIn("$ 243.00", rendered)
		self.assertIn("Selectivo al consumo @ (10%):", rendered)
		self.assertIn("$ 50.00", rendered)
		self.assertIn("Total impuestos:", rendered)
		self.assertIn("$ 293.00", rendered)

	def test_item_code_is_smaller_bold_left_aligned_and_escaped_below_the_item_name(self):
		template = self.environment.from_string(self.item_code_template)
		rendered = template.render(item=SimpleNamespace(item_code="SKU <001>"))

		self.assertIn('class="item-code"', rendered)
		self.assertIn("font-size: 10px", rendered)
		self.assertIn("font-weight: bold", rendered)
		self.assertIn("text-align: left", rendered)
		self.assertIn("SKU &lt;001&gt;", rendered)
		self.assertEqual(template.render(item=SimpleNamespace(item_code="")), "")

	def test_issuer_rnc_is_rendered_in_the_header_only_for_ecf(self):
		template = self.environment.from_string(self.issuer_template)
		rendered = template.render(
			doc=SimpleNamespace(name="ACC-SINV-1", dgii_ecf_type="31"),
			get_pos_invoice_issuer_tax_id=lambda invoice_name: "101010101",
		)
		without_ecf = template.render(
			doc=SimpleNamespace(name="ACC-SINV-2", dgii_ecf_type=""),
			get_pos_invoice_issuer_tax_id=lambda invoice_name: self.fail("must not query non-e-CF invoices"),
		)

		self.assertIn("RNC emisor:</b> 101010101", rendered)
		self.assertEqual(without_ecf, "")

	def test_issuer_tax_id_lookup_uses_central_ecf_metadata(self):
		api = SimpleNamespace(
			get_sales_invoice_receipt_metadata=Mock(return_value={"company_tax_id": "101010101"})
		)
		with patch("pos_next.api.dgii._get_ecf_api", return_value=api):
			self.assertEqual(get_pos_invoice_issuer_tax_id("ACC-SINV-1"), "101010101")

		api.get_sales_invoice_receipt_metadata.assert_called_once_with("ACC-SINV-1")

	def test_consumer_receipt_prints_ecf_without_buyer_name_or_tax_id(self):
		html = self.render_details(
			dgii_ecf_type="32",
			dgii_encf="E320000000001",
			sequence_expiry_date="31-12-2028",
			tax_id="101010101",
		)

		self.assertIn("<strong>Factura de Consumo Electrónica</strong>", html)
		self.assertIn("e-NCF:</b> E320000000001", html)
		self.assertIn("Vencimiento de secuencia:</b> 31-12-2028", html)
		self.assertLess(html.index("e-NCF:</b>"), html.index("Vencimiento de secuencia:</b>"))
		self.assertNotIn("Walk-in Customer", html)
		self.assertNotIn("101010101", html)
		self.assertNotIn("Razón social:", html)

	def test_consumer_receipt_prints_buyer_details_at_rfce_threshold(self):
		below_threshold = self.render_details(
			dgii_ecf_type="32",
			grand_total=249999.99,
			customer_name="Compañía de Prueba",
			tax_id="101010101",
		)
		at_threshold = self.render_details(
			dgii_ecf_type="32",
			grand_total=250000,
			customer_name="Compañía de Prueba",
			tax_id="101010101",
		)
		above_threshold = self.render_details(
			dgii_ecf_type="32",
			grand_total=250000.01,
			customer_name="Compañía de Prueba",
			tax_id="101010101",
		)

		self.assertNotIn("Razón social:", below_threshold)
		self.assertIn("Razón social:</b> Compañía de Prueba", at_threshold)
		self.assertIn("RNC/Cédula:</b> 101010101", at_threshold)
		self.assertIn("Razón social:</b> Compañía de Prueba", above_threshold)
		self.assertIn("RNC/Cédula:</b> 101010101", above_threshold)

	def test_identified_receipt_prints_legal_name_and_rnc(self):
		html = self.render_details(
			dgii_ecf_type="44",
			dgii_encf="E440000000001",
			customer_name="Compañía de Prueba",
			tax_id="101010101",
		)

		self.assertIn("<strong>Comprobante Electrónico para Regímenes Especiales</strong>", html)
		self.assertIn("Razón social:</b> Compañía de Prueba", html)
		self.assertIn("RNC/Cédula:</b> 101010101", html)
		self.assertNotIn("Vencimiento de secuencia:", html)

	def test_expiry_lookup_uses_central_ecf_metadata(self):
		api = SimpleNamespace(
			get_sales_invoice_receipt_metadata=Mock(return_value={"sequence_expiry_date": "31-12-2028"})
		)
		with patch("pos_next.api.dgii._get_ecf_api", return_value=api):
			self.assertEqual(get_pos_invoice_ecf_expiry_date("ACC-SINV-1"), "31-12-2028")

		api.get_sales_invoice_receipt_metadata.assert_called_once_with("ACC-SINV-1")

	def test_expiry_lookup_returns_none_when_central_metadata_has_no_expiry(self):
		api = SimpleNamespace(get_sales_invoice_receipt_metadata=Mock(return_value={"sequence_expiry_date": None}))
		with patch("pos_next.api.dgii._get_ecf_api", return_value=api):
			self.assertIsNone(get_pos_invoice_ecf_expiry_date("ACC-SINV-1"))

		api.get_sales_invoice_receipt_metadata.assert_called_once_with("ACC-SINV-1")

	def test_invoice_ecf_number_comes_from_the_central_ecf_metadata(self):
		api = SimpleNamespace(
			get_sales_invoice_receipt_metadata=Mock(return_value={"dgii_encf": "E310000000061"})
		)
		with patch("pos_next.api.dgii._get_ecf_api", return_value=api):
			self.assertEqual(get_pos_invoice_ecf_number("ACC-SINV-1"), "E310000000061")

		api.get_sales_invoice_receipt_metadata.assert_called_once_with("ACC-SINV-1")

	def test_invoice_ecf_number_is_missing_without_central_metadata(self):
		api = SimpleNamespace(get_sales_invoice_receipt_metadata=Mock(return_value=None))
		with patch("pos_next.api.dgii._get_ecf_api", return_value=api):
			self.assertIsNone(get_pos_invoice_ecf_number("ACC-SINV-1"))

	def test_invoice_ecf_number_is_missing_when_dgii_encf_is_not_installed(self):
		with patch("pos_next.api.dgii._get_ecf_api", return_value=None):
			self.assertIsNone(get_pos_invoice_ecf_number("ACC-SINV-1"))

	def test_fiscal_and_governmental_types_use_the_official_full_names(self):
		credit_fiscal = self.render_details(dgii_ecf_type="31", tax_id="101010101")
		governmental = self.render_details(dgii_ecf_type="45", tax_id="101010101")

		self.assertIn("<strong>Factura de Crédito Fiscal Electrónica</strong>", credit_fiscal)
		self.assertIn("<strong>Comprobante Electrónico Gubernamental</strong>", governmental)

	def test_qr_is_only_rendered_for_a_signed_accepted_ecf_and_keeps_dgii_print_dimensions(self):
		qr = {
			"qr_data_uri": "data:image/svg+xml;base64,PHN2Zz48L3N2Zz4=",
			"security_code": "ABC123",
			"signature_datetime": "01-12-2026 19:50:00",
		}
		template = self.environment.from_string(self.qr_template)
		html = template.render(doc=SimpleNamespace(name="INV-1"), get_pos_invoice_ecf_qr=lambda name: qr)
		no_qr = template.render(doc=SimpleNamespace(name="INV-2"), get_pos_invoice_ecf_qr=lambda name: None)

		self.assertIn(qr["qr_data_uri"], html)
		self.assertIn("width: 22mm; height: 22mm", html)
		self.assertIn("padding: 3mm", html)
		self.assertIn("text-align: center", html)
		self.assertIn("margin-bottom: 20mm", html)
		self.assertIn("Código de seguridad:</strong> ABC123", html)
		self.assertNotIn("<img", no_qr)

	def test_qr_lookup_delegates_to_the_central_dgii_api(self):
		qr = {"qr_data_uri": "data:image/svg+xml;base64,PHN2Zz48L3N2Zz4="}
		api = SimpleNamespace(get_sales_invoice_qr=unittest.mock.Mock(return_value=qr))

		with patch("pos_next.api.dgii._get_ecf_api", return_value=api):
			result = get_pos_invoice_ecf_qr("ACC-SINV-1")

		self.assertEqual(result, qr)
		api.get_sales_invoice_qr.assert_called_once_with("ACC-SINV-1")

	def test_non_ecf_invoice_keeps_generic_customer_line(self):
		html = self.render_details()

		self.assertIn("Cliente:</b> Walk-in Customer", html)
		self.assertNotIn("Factura de Crédito Fiscal Electrónica", html)


if __name__ == "__main__":
	unittest.main()