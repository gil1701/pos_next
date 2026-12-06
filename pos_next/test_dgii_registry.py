"""Tests for parsing the DGII taxpayer registry export."""

import json
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from pos_next.api.dgii import (
	_has_doctype,
	_get_or_create_dgii_customer,
	_replace_taxpayer_registry,
	build_dgii_customer_fields,
)
from pos_next.dgii_registry import (
	is_active_taxpayer_status,
	normalize_tax_id,
	parse_dgii_registry_archive,
	parse_dgii_registry_file,
)


class TestDGIIRegistryParser(unittest.TestCase):
	def test_taxpayer_doctype_searches_by_name_and_tax_id(self):
		doctype_path = (
			Path(__file__).parent
			/ "pos_next"
			/ "doctype"
			/ "pos_dgii_taxpayer"
			/ "pos_dgii_taxpayer.json"
		)
		doctype = json.loads(doctype_path.read_text())

		self.assertEqual(doctype["title_field"], "legal_name")
		self.assertEqual(
			doctype["search_fields"].split(","),
			["legal_name", "trade_name", "tax_id"],
		)

	def test_has_doctype_recognizes_single_doctypes_without_tables(self):
		fake_frappe = Mock()
		fake_frappe.db.exists.return_value = True
		fake_frappe.get_meta.return_value.issingle = True

		with patch("pos_next.api.dgii.frappe", fake_frappe):
			self.assertTrue(_has_doctype("POS DGII Registry"))

		fake_frappe.db.table_exists.assert_not_called()
	def test_empty_import_does_not_delete_the_current_registry(self):
		fake_frappe = Mock()
		with patch("pos_next.api.dgii.frappe", fake_frappe):
			with self.assertRaisesRegex(ValueError, "No se encontraron"):
				_replace_taxpayer_registry(iter(()))

		fake_frappe.db.delete.assert_not_called()

	def test_parses_comma_csv_and_normalizes_rnc_format(self):
		records = parse_dgii_registry_file(
			"RNC/Cédula,Nombre/Razón Social,Nombre Comercial,Estado,Actividad Económica\n"
			"101-01010-1,Compañía de Prueba,Prueba SRL,ACTIVO,Servicios"
		)

		self.assertEqual(
			records,
			[
				{
					"tax_id": "101010101",
					"legal_name": "Compañía de Prueba",
					"trade_name": "Prueba SRL",
					"status": "ACTIVO",
					"economic_activity": "Servicios",
					"business_start_date": "",
					"regime": "",
				}
			],
		)

	def test_parses_semicolon_latin_1_file_with_metadata_before_header(self):
		content = (
			"Listado de contribuyentes\nRNC;Razón Social;Estado;Régimen de pago\n"
			"001-1234567-8;José Pérez;ACTIVO;NORMAL"
		).encode("cp1252")

		record = parse_dgii_registry_file(content)[0]
		self.assertEqual(record["tax_id"], "00112345678")
		self.assertEqual(record["legal_name"], "José Pérez")
		self.assertEqual(record["regime"], "NORMAL")

	def test_sniffer_ignores_commas_inside_semicolon_delimited_names(self):
		record = parse_dgii_registry_file(
			"RNC;Razón Social;Estado\n101010101;Compañía, S.A.;ACTIVO"
		)[0]
		self.assertEqual(record["legal_name"], "Compañía, S.A.")

	def test_rejects_files_without_required_columns(self):
		with self.assertRaisesRegex(ValueError, "No se reconocieron"):
			parse_dgii_registry_file("RNC,Nombre\n101010101,Empresa")

	def test_restores_leading_zero_removed_from_numeric_registry_export(self):
		records = parse_dgii_registry_file(
			"RNC,Razón Social,Estado\n12345678,Empresa,ACTIVO\n1234567890,Persona,ACTIVO"
		)
		self.assertEqual([record["tax_id"] for record in records], ["012345678", "01234567890"])

	def test_rejects_duplicate_ids_and_invalid_status_rows(self):
		with self.assertRaisesRegex(ValueError, "más de un registro"):
			parse_dgii_registry_file(
				"RNC,Nombre,Estado\n101010101,Empresa,ACTIVO\n101010101,Empresa,ACTIVO"
			)

		with self.assertRaisesRegex(ValueError, "no tiene 9 u 11 dígitos"):
			parse_dgii_registry_file("RNC,Nombre,Estado\n123,Empresa,ACTIVO")

	def test_only_active_statuses_are_accepted_as_active(self):
		self.assertTrue(is_active_taxpayer_status("ACTIVO"))
		self.assertTrue(is_active_taxpayer_status("Activa"))
		self.assertFalse(is_active_taxpayer_status("Suspendido"))
		self.assertEqual(normalize_tax_id("001-1234567-8"), "00112345678")

	def test_parses_csv_from_dgii_zip_archive(self):
		import io
		import zipfile

		archive = io.BytesIO()
		with zipfile.ZipFile(archive, "w") as zip_file:
			zip_file.writestr(
				"RNC_CONTRIBUYENTES.csv",
				"RNC,Razón Social,Actividad Económica,Fecha de inicio operaciones,Estado,Régimen de pago\n"
				"101-01010-1,Compañía de Prueba,Servicios,01/02/2003,ACTIVO,NORMAL\n",
			)

		record = parse_dgii_registry_archive(archive.getvalue())[0]
		self.assertEqual(record["tax_id"], "101010101")
		self.assertEqual(record["legal_name"], "Compañía de Prueba")
		self.assertEqual(record["trade_name"], "")
		self.assertEqual(record["economic_activity"], "Servicios")
		self.assertEqual(record["business_start_date"], "01/02/2003")
		self.assertEqual(record["regime"], "NORMAL")

	def test_maps_verified_registry_record_to_erpnext_customer_fields(self):
		fields = build_dgii_customer_fields(
			{
					"tax_id": "101010101",
					"legal_name": "Compañía de Prueba",
					"trade_name": "Prueba SRL",
					"status": "ACTIVO",
					"economic_activity": "Servicios",
					"business_start_date": "01/02/2003",
					"regime": "NORMAL",
			}
		)

		self.assertEqual(fields["customer_name"], "Compañía de Prueba")
		self.assertEqual(fields["customer_type"], "Company")
		self.assertEqual(fields["tax_id"], "101010101")
		self.assertEqual(fields["custom_dgii_trade_name"], "Prueba SRL")
		self.assertEqual(fields["custom_dgii_taxpayer_status"], "ACTIVO")
		self.assertEqual(fields["custom_dgii_economic_activity"], "Servicios")
		self.assertEqual(fields["custom_dgii_business_start_date"], "01/02/2003")
		self.assertEqual(fields["custom_dgii_tax_regime"], "NORMAL")

	def test_uses_individual_type_for_eleven_digit_cedula(self):
		fields = build_dgii_customer_fields({"tax_id": "00112345678", "legal_name": "Persona"})
		self.assertEqual(fields["customer_type"], "Individual")

	def test_creates_customer_from_verified_registry_fields(self):
		customer = Mock()
		customer.customer_name = "Compañía de Prueba"
		fake_frappe = Mock()
		fake_frappe.db.sql.return_value = []
		fake_frappe.get_meta.return_value.has_field.return_value = True
		fake_frappe.get_cached_doc.return_value = {
			"customer_group": "Retail",
			"territory": "All Territories",
		}
		fake_frappe.get_doc.return_value = customer
		fake_frappe.has_permission.return_value = True

		with (
			patch("pos_next.api.dgii.frappe", fake_frappe),
			patch("pos_next.api.customers._resolve_leaf_customer_group", return_value="Retail"),
			patch("pos_next.api.customers._resolve_leaf_territory", return_value="All Territories"),
		):
			created_customer, created = _get_or_create_dgii_customer(
				{
					"tax_id": "101010101",
					"legal_name": "Compañía de Prueba",
					"trade_name": "Prueba SRL",
					"status": "ACTIVO",
					"economic_activity": "Servicios",
					"business_start_date": "01/02/2003",
					"regime": "NORMAL",
				},
				{"company": "Empresa de Prueba", "pos_profile": "POSNEXT"},
			)

		self.assertTrue(created)
		self.assertIs(created_customer, customer)
		self.assertEqual(fake_frappe.get_doc.call_args.args[0]["customer_type"], "Company")
		self.assertEqual(fake_frappe.get_doc.call_args.args[0]["customer_group"], "Retail")
		self.assertEqual(fake_frappe.get_doc.call_args.args[0]["custom_dgii_tax_regime"], "NORMAL")
		self.assertEqual(
			fake_frappe.get_doc.call_args.args[0]["custom_dgii_business_start_date"], "01/02/2003"
		)
		customer.insert.assert_called_once_with(ignore_permissions=True)


if __name__ == "__main__":
	unittest.main()