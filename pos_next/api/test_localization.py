# Copyright (c) 2026, BrainWise and contributors
"""pos_next's own translations win over other apps' in the POS dictionary."""

import unittest
from types import SimpleNamespace
from unittest.mock import patch

from pos_next.api import localization


class TestAppTranslationsPrecedence(unittest.TestCase):
	def test_pos_next_csv_overrides_other_apps(self):
		merged = {"Clear": "Limpiar", "Apply": "Aplicar", "Save": "Guardar"}
		own = {"Clear": "Borrar", "Apply": "Aplicar"}
		with (
			patch.object(localization.translate, "get_all_translations", return_value=merged),
			patch.object(localization.translate, "get_translations_from_apps", return_value=own) as own_apps,
			patch.object(localization.translate, "get_user_translations", return_value={"Save": "Guardar"}),
			patch.object(localization.frappe.local, "lang", "es", create=True),
		):
			result = localization.get_app_translations()
		own_apps.assert_called_once_with("es", ["pos_next"])
		self.assertEqual(result, {"Clear": "Borrar", "Apply": "Aplicar", "Save": "Guardar"})
		self.assertEqual(merged["Clear"], "Limpiar")

	def test_unsupported_translation_language_falls_back_to_english(self):
		with (
			patch.object(localization.translate, "get_all_translations", return_value={}) as all_translations,
			patch.object(localization.translate, "get_translations_from_apps", return_value={}) as own_apps,
			patch.object(localization.translate, "get_user_translations", return_value={}) as user_translations,
			patch.object(localization.frappe.local, "lang", "ar", create=True),
		):
			localization.get_app_translations()

		all_translations.assert_called_once_with("en")
		own_apps.assert_called_once_with("en", ["pos_next"])
		user_translations.assert_called_once_with("en")


class TestAllowedLocales(unittest.TestCase):
	def test_defaults_to_english_and_spanish(self):
		with (
			patch.object(localization.frappe, "get_all", return_value=[]),
		):
			self.assertEqual(localization.get_allowed_locales_from_settings(), {"en", "es"})

	def test_filters_legacy_languages_from_profile_settings(self):
		settings = type("Settings", (), {"allowed_locales": [
			{"language": "ar"}, {"language": "es"}, {"language": "pt-br"}
		]})()
		with (
			patch.object(localization.frappe, "get_all", return_value=[{"name": "POS Settings"}]),
			patch.object(localization.frappe, "get_doc", return_value=settings),
		):
			self.assertEqual(localization.get_allowed_locales_from_settings(), {"es"})

	def test_legacy_profile_with_no_supported_languages_uses_defaults(self):
		settings = type("Settings", (), {"allowed_locales": [{"language": "ar"}]})()
		with (
			patch.object(localization.frappe, "get_all", return_value=[{"name": "POS Settings"}]),
			patch.object(localization.frappe, "get_doc", return_value=settings),
		):
			self.assertEqual(localization.get_allowed_locales_from_settings(), {"en", "es"})

	def test_user_language_outside_supported_set_falls_back_to_english(self):
		with (
			patch.object(localization.frappe, "session", SimpleNamespace(user="cashier@example.com")),
			patch.object(localization.frappe.db, "get_value", return_value="ar"),
		):
			self.assertEqual(localization.get_user_language()["locale"], "en")

	def test_change_user_language_rejects_unsupported_locale(self):
		with (
			patch.object(localization.frappe, "session", SimpleNamespace(user="cashier@example.com")),
			patch.object(localization.frappe.db, "get_value", return_value=1),
			patch.object(localization.frappe, "throw", side_effect=ValueError("unsupported")),
			patch.object(localization.frappe.db, "set_value") as set_value,
			self.assertRaises(ValueError),
		):
			localization.change_user_language("ar")
		set_value.assert_not_called()

	def test_requested_language_overrides_the_session_language(self):
		with (
			patch.object(
				localization.translate, "get_all_translations", return_value={}
			) as all_translations,
			patch.object(
				localization.translate, "get_translations_from_apps", return_value={}
			) as own_apps,
			patch.object(
				localization.translate, "get_user_translations", return_value={}
			) as user_translations,
			patch.object(localization.frappe.local, "lang", "en", create=True),
		):
			localization.get_app_translations(lang="es")

		all_translations.assert_called_once_with("es")
		own_apps.assert_called_once_with("es", ["pos_next"])
		user_translations.assert_called_once_with("es")
