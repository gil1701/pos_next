"""Tests for e-CF buyer details in the POS receipt print format."""

import json
import re
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from jinja2 import Environment

from pos_next.api.dgii import (
	_refresh_ecf_status_for_print,
	get_pos_invoice_ecf_expiry_date,
	get_pos_invoice_issuer_tax_id,
)
from pos_next.install import _inject_receipt_ecf_details

APP_ROOT = Path(__file__).resolve().parent
RECEIPT_PATH = APP_ROOT / "pos_next" / "print_format" / "pos_next_receipt" / "pos_next_receipt.json"
RECEIPT_DETAILS_PATH = RECEIPT_PATH.with_name("ecf_details.html")
RECEIPT_ISSUER_PATH = RECEIPT_PATH.with_name("ecf_issuer.html")
RECEIPT_QR_PATH = RECEIPT_PATH.with_name("ecf_qr.html")
RECEIPT_TAXES_PATH = RECEIPT_PATH.with_name("tax_breakdown.html")
RECEIPT_ITEM_CODE_PATH = RECEIPT_PATH.with_name("item_code.html")


class TestReceiptEcfDetails(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		cls.source_html = json.loads(RECEIPT_PATH.read_text(encoding="utf-8"))["html"]
		cls.details_template = RECEIPT_DETAILS_PATH.read_text(encoding="utf-8")
		cls.issuer_template = RECEIPT_ISSUER_PATH.read_text(encoding="utf-8")
		cls.qr_template = RECEIPT_QR_PATH.read_text(encoding="utf-8")
		cls.taxes_template = RECEIPT_TAXES_PATH.read_text(encoding="utf-8")
		cls.item_code_template = RECEIPT_ITEM_CODE_PATH.read_text(encoding="utf-8")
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
		)

		self.assertIn("<!-- POS Next DGII issuer RNC -->", html)
		self.assertIn("<!-- POS Next DGII receipt details -->", html)
		self.assertIn("<!-- POS Next DGII receipt QR -->", html)
		self.assertIn("<!-- POS Next tax breakdown -->", html)
		self.assertIn("Total impuestos:", html)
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
		self.assertNotIn("Desarrollado por POS Next", html)
		self.assertLess(html.index("<!-- POS Next item code -->"), html.index('<div class="row item-details">'))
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
			),
			html,
		)

	def test_tax_template_prints_each_description_and_exact_amount(self):
		template = self.environment.from_string(self.taxes_template)
		rendered = template.render(
			doc=SimpleNamespace(
				grand_total=136.5,
				total_taxes_and_charges=36.5,
				taxes=[
					{
						"description": "ITBIS",
						"account_head": "ITBIS - C",
						"rate": 18,
						"charge_type": "On Net Total",
						"tax_amount": 18,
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
		)

		self.assertIn("ITBIS (18%):", rendered)
		self.assertIn("$ 18.00", rendered)
		self.assertIn("Selectivo al consumo (18.5%):", rendered)
		self.assertIn("$ 18.50", rendered)
		self.assertIn("Total impuestos:", rendered)
		self.assertIn("$ 36.50", rendered)
		self.assertNotIn("Subtotal:", rendered)

	def test_receipt_prints_discount_total_for_all_item_units(self):
		html = _inject_receipt_ecf_details(
			self.source_html,
			self.details_template,
			self.qr_template,
			self.issuer_template,
			self.taxes_template,
			self.item_code_template,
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
		)
		start = html.index("{%- for item in doc.items -%}")
		end_marker = "{%- endfor -%}"
		end = html.index(end_marker, start) + len(end_marker)
		item_template = self.environment.from_string(html[start:end])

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
			doc=SimpleNamespace(items=[regular_item]),
			currency_symbol="$",
			_pos_next_credit_note=False,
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
			doc=SimpleNamespace(items=[discounted_item]),
			currency_symbol="$",
			_pos_next_credit_note=False,
		)
		self.assertIn("$ 1,500.00", discounted_receipt)
		self.assertIn("$ 3,000.00", discounted_receipt)
		self.assertIn("$ 100.00", discounted_receipt)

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
		)

		self.assertIn("ITBIS (18%):", rendered)
		self.assertIn("$ 243.00", rendered)
		self.assertIn("Selectivo al consumo (10%):", rendered)
		self.assertIn("$ 50.00", rendered)
		self.assertIn("Total impuestos:", rendered)
		self.assertIn("$ 293.00", rendered)

	def test_item_code_is_small_left_aligned_and_escaped_below_the_item_name(self):
		template = self.environment.from_string(self.item_code_template)
		rendered = template.render(item=SimpleNamespace(item_code="SKU <001>"))

		self.assertIn('class="item-code"', rendered)
		self.assertIn("font-size: 9px", rendered)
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

	def test_issuer_tax_id_lookup_reads_the_issuing_company_only_for_ecf(self):
		invoice = SimpleNamespace(dgii_ecf_type="31", company="Compañía de Prueba")
		invoice.get = lambda fieldname: getattr(invoice, fieldname, None)
		fake_frappe = SimpleNamespace(
			has_permission=lambda *args: True,
			get_doc=lambda *args: invoice,
			db=SimpleNamespace(get_value=lambda *args: "101010101"),
		)
		with patch("pos_next.api.dgii.frappe", fake_frappe):
			self.assertEqual(get_pos_invoice_issuer_tax_id("ACC-SINV-1"), "101010101")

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

	def test_expiry_lookup_uses_ecf_snapshot_and_formats_the_date(self):
		fake_frappe = SimpleNamespace(
			has_permission=lambda *args: True,
			get_installed_apps=lambda: ["dgii_encf"],
			get_meta=lambda doctype: SimpleNamespace(issingle=True, has_field=lambda fieldname: True),
			db=SimpleNamespace(
				exists=lambda *args: True,
				get_value=lambda *args: "E310000000001",
			),
			get_all=lambda *args, **kwargs: [
				{"sequence_expiry_date": "2028-12-31", "ecf_sequence": "SEQ-1"}
			],
		)
		with patch("pos_next.api.dgii.frappe", fake_frappe):
			self.assertEqual(get_pos_invoice_ecf_expiry_date("ACC-SINV-1"), "31-12-2028")

	def test_expiry_lookup_falls_back_to_the_linked_sequence(self):
		fake_frappe = SimpleNamespace(
			has_permission=lambda *args: True,
			get_installed_apps=lambda: ["dgii_encf"],
			get_meta=lambda doctype: SimpleNamespace(issingle=True, has_field=lambda fieldname: True),
			db=SimpleNamespace(
				exists=lambda *args: True,
				get_value=lambda doctype, *args: {
					"Sales Invoice": "E310000000001",
					"ECF Sequence": "2029-01-31",
				}.get(doctype),
			),
			get_all=lambda *args, **kwargs: [
				{"sequence_expiry_date": None, "ecf_sequence": "SEQ-1"}
			],
		)
		with patch("pos_next.api.dgii.frappe", fake_frappe):
			self.assertEqual(get_pos_invoice_ecf_expiry_date("ACC-SINV-1"), "31-01-2029")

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

	def test_print_status_refreshes_submitted_track_id_before_qr_lookup(self):
		ecf = {"name": "E310000000001", "dgii_status": "Enviado", "track_id": "TRACK-1"}
		fake_frappe = SimpleNamespace(
			has_permission=lambda *args: True,
			db=SimpleNamespace(get_value=lambda *args: "Aceptado"),
		)
		with (
			patch("pos_next.api.dgii.frappe", fake_frappe),
			patch("pos_next.api.dgii._query_ecf_dgii_status", return_value={"status": "Aceptado"}) as query,
		):
			status = _refresh_ecf_status_for_print(ecf)

		self.assertEqual(status, "Aceptado")
		query.assert_called_once_with(ecf["name"])

	def test_print_status_refresh_skips_accepted_or_unauthorized_documents(self):
		accepted = {"name": "E310000000001", "dgii_status": "Aceptado", "track_id": "TRACK-1"}
		pending = {"name": "E310000000002", "dgii_status": "Enviado", "track_id": "TRACK-2"}
		fake_frappe = SimpleNamespace(
			has_permission=lambda *args: False,
			db=SimpleNamespace(get_value=lambda *args: "Enviado"),
		)
		with (
			patch("pos_next.api.dgii.frappe", fake_frappe),
			patch("pos_next.api.dgii._query_ecf_dgii_status") as query,
		):
			self.assertEqual(_refresh_ecf_status_for_print(accepted), "Aceptado")
			self.assertEqual(_refresh_ecf_status_for_print(pending), "Enviado")

		query.assert_not_called()

	def test_print_status_refresh_failure_keeps_the_saved_status(self):
		ecf = {"name": "E310000000001", "dgii_status": "Enviado", "track_id": "TRACK-1"}
		fake_frappe = SimpleNamespace(
			has_permission=lambda *args: True,
			db=SimpleNamespace(get_value=lambda *args: "Enviado"),
		)
		with (
			patch("pos_next.api.dgii.frappe", fake_frappe),
			patch("pos_next.api.dgii._query_ecf_dgii_status", side_effect=TimeoutError),
		):
			status = _refresh_ecf_status_for_print(ecf)

		self.assertEqual(status, "Enviado")

	def test_non_ecf_invoice_keeps_generic_customer_line(self):
		html = self.render_details()

		self.assertIn("Cliente:</b> Walk-in Customer", html)
		self.assertNotIn("Factura de Crédito Fiscal Electrónica", html)


if __name__ == "__main__":
	unittest.main()