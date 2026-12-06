"""Tests for Spanish POS translation coverage and formatting tokens."""

import csv
import json
import re
import unittest
from collections import Counter
from pathlib import Path

from pos_next.test_ar_translations import used_keys

APP_ROOT = Path(__file__).resolve().parent
AR_CSV = APP_ROOT / "translations" / "ar.csv"
ES_CSV = APP_ROOT / "translations" / "es.csv"
PRINT_FORMATS = [
	APP_ROOT / "pos_next" / "print_format" / "pos_next_eod_report" / "pos_next_eod_report.json",
	APP_ROOT / "pos_next" / "print_format" / "pos_next_receipt" / "pos_next_receipt.json",
]
PRINT_INVOICE_JS = APP_ROOT.parent / "POS" / "src" / "utils" / "printInvoice.js"
PRINT_LANGUAGE_JS = APP_ROOT.parent / "POS" / "src" / "utils" / "printLanguage.js"
INSTALL_PY = APP_ROOT / "install.py"
POS_DOCTYPE_PATHS = [
	"bank_deposits/bank_deposits.json",
	"brainwise_branding/brainwise_branding.json",
	"offline_expense_sync/offline_expense_sync.json",
	"offline_invoice_sync/offline_invoice_sync.json",
	"one_time_customer_offer_usage/one_time_customer_offer_usage.json",
	"pos_allowed_locale/pos_allowed_locale.json",
	"pos_barcode_rules/pos_barcode_rules.json",
	"pos_brands_detail/pos_brands_detail.json",
	"pos_closing_shift/pos_closing_shift.json",
	"pos_closing_shift_detail/pos_closing_shift_detail.json",
	"pos_closing_shift_expense/pos_closing_shift_expense.json",
	"pos_closing_shift_taxes/pos_closing_shift_taxes.json",
	"pos_coupon/pos_coupon.json",
	"pos_coupon_detail/pos_coupon_detail.json",
	"pos_dgii_registry/pos_dgii_registry.json",
	"pos_dgii_taxpayer/pos_dgii_taxpayer.json",
	"pos_district/pos_district.json",
	"pos_expense_cancel_role/pos_expense_cancel_role.json",
	"pos_governorate/pos_governorate.json",
	"pos_offer/pos_offer.json",
	"pos_offer_detail/pos_offer_detail.json",
	"pos_opening_shift/pos_opening_shift.json",
	"pos_opening_shift_detail/pos_opening_shift_detail.json",
	"pos_payment_entry_reference/pos_payment_entry_reference.json",
	"pos_profile_expense_account/pos_profile_expense_account.json",
	"pos_settings/pos_settings.json",
	"referral_code/referral_code.json",
	"sales_invoice_reference/sales_invoice_reference.json",
	"sales_person_brand_commission/sales_person_brand_commission.json",
	"sales_person_item_commission/sales_person_item_commission.json",
	"sales_person_item_group_commission/sales_person_item_group_commission.json",
	"wallet/wallet.json",
	"wallet_transaction/wallet_transaction.json",
]
AUTH_DOCTYPE_PATHS = [
	"pos_authorization_approver/pos_authorization_approver.json",
	"pos_authorization_log/pos_authorization_log.json",
	"pos_authorization_rule/pos_authorization_rule.json",
	"pos_authorization_settings/pos_authorization_settings.json",
]
APP_DOCTYPES = [
	APP_ROOT / "pos_next" / "doctype" / path for path in POS_DOCTYPE_PATHS
] + [APP_ROOT / "pos_next_auth_gate" / "doctype" / path for path in AUTH_DOCTYPE_PATHS]

PLACEHOLDER = re.compile(r"\{[^{}]+\}")
HTML_TAG = re.compile(r"<[^>]*>")
PRINT_FORMAT_LABELS = {
	"pos_next_eod_report": {
		"END-OF-DAY REPORT": "REPORTE DE CIERRE DEL DÍA",
		"Session": "Turno",
		"Profile": "Perfil",
		"Cashier": "Cajero",
		"Opened": "Abierto",
		"Closed": "Cerrado",
		"Closing Shift": "Cierre de turno",
		"Sales Totals": "Totales de ventas",
		"Invoice Count": "Cantidad de facturas",
		"Total Qty": "Cantidad total",
		"Net": "Neto",
		"Tax": "Impuesto",
		"Grand Total": "Total general",
		"Items Sold": "Artículos vendidos",
		"Taxes": "Impuestos",
		"No tax rows": "No hay impuestos",
		"Payments": "Pagos",
		"Opening": "Apertura",
		"Expected": "Esperado",
		"Counted": "Contado",
		"Difference": "Diferencia",
		"Final Summary": "Resumen final",
		"Total Expected": "Total esperado",
		"Total Counted": "Total contado",
		"Short / Over": "Faltante / sobrante",
		"Printed at": "Impreso el",
		"Printed by": "Impreso por",
	},
	"pos_next_receipt": {
		"TAX INVOICE": "FACTURA FISCAL",
		"Invoice:": "Factura:",
		"Date:": "Fecha:",
		"Customer": "Cliente",
		"Sales Person": "Vendedor",
		"Coupon:": "Cupón:",
		"Status:": "Estado:",
		"PARTIAL PAYMENT": "PAGO PARCIAL",
		"FREE": "GRATIS",
		"Discount": "Descuento",
		"Serial No:": "N.º de serie:",
		"Subtotal:": "Subtotal:",
		"Tax:": "Impuesto:",
		"Additional Discount": "Descuento adicional",
		"TOTAL:": "TOTAL:",
		"Payments:": "Pagos:",
		"Total Paid:": "Total pagado:",
		"Change:": "Cambio:",
		"BALANCE DUE:": "SALDO PENDIENTE:",
		"Thank you for your business!": "¡Gracias por su preferencia!",
	},
}


def read_catalog(path):
	with path.open(encoding="utf-8", newline="") as file:
		rows = csv.reader(file)
		return {
			(row[0].replace(r"\n", "\n"), row[2] if len(row) > 2 else ""): row[1].replace(
				r"\n", "\n"
			)
			for row in rows
			if len(row) >= 2
		}


class TestSpanishTranslations(unittest.TestCase):
	def test_catalog_covers_all_arabic_translation_keys(self):
		self.assertTrue(set(read_catalog(AR_CSV)).issubset(read_catalog(ES_CSV)))

	def test_every_frontend_key_has_a_spanish_translation(self):
		spanish_keys = read_catalog(ES_CSV)
		missing = sorted(
			(source, context)
			for source, context in used_keys()
			if (source, context) not in spanish_keys
		)
		self.assertFalse(missing, f"Missing Spanish translations: {missing}")

	def test_translations_preserve_placeholders_html_and_newlines(self):
		for (source, context), translated in read_catalog(ES_CSV).items():
			with self.subTest(source=source, context=context):
				self.assertTrue(translated.strip())
				self.assertEqual(Counter(PLACEHOLDER.findall(source)), Counter(PLACEHOLDER.findall(translated)))
				self.assertEqual(HTML_TAG.findall(source), HTML_TAG.findall(translated))
				self.assertEqual(source.count("\n"), translated.count("\n"))

	def test_all_custom_documents_and_print_formats_have_spanish_translations(self):
		spanish_keys = read_catalog(ES_CSV)
		required = set()
		for path in APP_DOCTYPES:
			doc = json.loads(path.read_text(encoding="utf-8"))
			required.add(doc["name"])
			required.update(field["label"] for field in doc.get("fields", []) if field.get("label"))

		for path in PRINT_FORMATS:
			html = json.loads(path.read_text(encoding="utf-8"))["html"]
			format_name = path.parent.name
			for source, translated in PRINT_FORMAT_LABELS[format_name].items():
				required.add(source)
				with self.subTest(print_format=format_name, source=source):
					self.assertIn(translated, html)
			self.assertNotRegex(html, r"_\s*\(")
			self.assertIn('"Cash": "Efectivo"', html)

		missing = sorted(key for key in required if (key, "") not in spanish_keys)
		self.assertFalse(missing, f"Missing Spanish document translations: {missing}")

	def test_print_formats_group_currency_and_use_the_active_language(self):
		for path in PRINT_FORMATS:
			data = json.loads(path.read_text(encoding="utf-8"))
			html = data["html"]
			with self.subTest(print_format=data["name"]):
				self.assertIn('"{:,.2f}".format(', html)
				self.assertNotRegex(html, r"""[\"']%\.2f[\"']\s*\|\s*format\(""")
			self.assertFalse(data.get("default_print_language"))

	def test_all_invoice_print_paths_use_the_active_language_and_translations(self):
		source = PRINT_INVOICE_JS.read_text(encoding="utf-8")
		silent_print = source.split("export async function silentPrintDoc", 1)[1].split(
			"\n}", 1
		)[0]
		receipt_builder = source.split("export function buildReceiptHTML", 1)[1].split(
			"export function printInvoiceCustom", 1
		)[0]

		self.assertIn("_lang: getPrintLanguage()", silent_print)
		self.assertIn('t("Discount")', receipt_builder)
		self.assertIn("t(p.mode_of_payment)", receipt_builder)
		self.assertIn('t("Additional Discount")', receipt_builder)
		self.assertNotIn('t("Powered by")', receipt_builder)
		self.assertNotIn("BrainWise", receipt_builder)
		self.assertIn("translatePrintLabel", source)

		print_language = PRINT_LANGUAGE_JS.read_text(encoding="utf-8")
		self.assertIn('"Invoice #:": "Factura n.º:"', print_language)
		self.assertIn('Cash: "Efectivo"', print_language)

	def test_install_and_migrate_reload_the_app_print_formats(self):
		source = INSTALL_PY.read_text(encoding="utf-8")
		for print_format in ("pos_next_eod_report", "pos_next_receipt"):
			with self.subTest(print_format=print_format):
				self.assertIn(f'"{print_format}"', source)
		reload_call = 'frappe.reload_doc("pos_next", "print_format", print_format, force=True)'
		self.assertIn(reload_call, source)
		self.assertIn('frappe.db.set_value(', source)
		self.assertIn('"html",', source)
		self.assertEqual(source.count("\n\t\tsync_print_formats()"), 2)


if __name__ == "__main__":
	unittest.main()
