import ast
import unittest
from pathlib import Path

from pos_next.permission_sync import (
	MANAGED_PERMISSION_PREFIX,
	build_permission_sync_plan,
)
from pos_next.install_guard import is_legacy_erpnext_pos_settings


class TestPermissionSyncPlan(unittest.TestCase):
	def test_keeps_standard_matrix_and_preserves_site_customizations(self):
		standard_permissions = [
			{"role": "Accounts User", "permlevel": 0, "read": 1, "create": 1},
			{"role": "Accounts Manager", "permlevel": 0, "read": 1, "create": 1},
			{"role": "Auditor", "permlevel": 0, "read": 1, "create": 0},
		]
		custom_permissions = [
			{"name": "custom_accounts_user", "role": "Accounts User", "permlevel": 0, "read": 1, "create": 0},
			{"name": "posnext_cashier", "role": "POSNext Cashier", "permlevel": 0, "read": 1},
		]
		app_permissions = [
			{
				"name": "nexus_manager",
				"parent": "Journal Entry",
				"role": "Nexus POS Manager",
				"permlevel": 0,
				"read": 1,
				"create": 0,
			}
		]

		upserts, obsolete = build_permission_sync_plan(
			"Journal Entry", standard_permissions, custom_permissions, app_permissions
		)

		rows_by_role = {row["role"]: row for row in upserts}
		self.assertNotIn("Accounts User", rows_by_role)
		self.assertEqual(rows_by_role["Accounts Manager"]["create"], 1)
		self.assertEqual(rows_by_role["Auditor"]["create"], 0)
		self.assertEqual(rows_by_role["Nexus POS Manager"]["create"], 0)
		self.assertTrue(rows_by_role["Accounts Manager"]["name"].startswith(MANAGED_PERMISSION_PREFIX))
		self.assertEqual(obsolete, [])
		self.assertNotIn("custom_accounts_user", obsolete)

	def test_plan_is_idempotent_and_removes_only_stale_managed_rows(self):
		standard_permissions = [
			{"role": "Accounts Manager", "permlevel": 0, "read": 1, "create": 1},
		]
		first_upserts, _ = build_permission_sync_plan(
			"Journal Entry", standard_permissions, [], []
		)
		second_upserts, second_obsolete = build_permission_sync_plan(
			"Journal Entry", standard_permissions, first_upserts, []
		)

		self.assertEqual(first_upserts, second_upserts)
		self.assertEqual(second_obsolete, [])

		_, obsolete = build_permission_sync_plan(
			"Journal Entry",
			[],
			[{"name": f"{MANAGED_PERMISSION_PREFIX}stale", "role": "Deleted Role", "permlevel": 0}],
			[],
		)
		self.assertEqual(obsolete, [f"{MANAGED_PERMISSION_PREFIX}stale"])

	def test_permission_sync_runs_after_fixture_sync_and_migration(self):
		app_dir = Path(__file__).parent
		hooks_tree = ast.parse((app_dir / "hooks.py").read_text(encoding="utf-8"))
		hook_values = {}
		for node in hooks_tree.body:
			if isinstance(node, ast.Assign):
				for target in node.targets:
					if isinstance(target, ast.Name) and target.id in {"after_sync", "after_migrate"}:
						hook_values[target.id] = ast.literal_eval(node.value)

		self.assertEqual(hook_values.get("after_sync"), "pos_next.install.after_sync")
		self.assertEqual(hook_values.get("after_migrate"), "pos_next.install.after_migrate")

		install_tree = ast.parse((app_dir / "install.py").read_text(encoding="utf-8"))
		functions = {
			node.name: node for node in install_tree.body if isinstance(node, ast.FunctionDef)
		}
		for hook_name in ("after_sync", "after_migrate"):
			called_functions = {
				node.func.id
				for node in ast.walk(functions[hook_name])
				if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
			}
			self.assertIn("sync_permission_matrix", called_functions)

	def test_install_lifecycle_keeps_app_setup_automated(self):
		app_dir = Path(__file__).parent
		hooks_tree = ast.parse((app_dir / "hooks.py").read_text(encoding="utf-8"))
		hook_values = {}
		for node in hooks_tree.body:
			if isinstance(node, ast.Assign):
				for target in node.targets:
					if isinstance(target, ast.Name) and target.id in {
						"after_install",
						"after_sync",
						"after_migrate",
					}:
						hook_values[target.id] = ast.literal_eval(node.value)

		self.assertEqual(hook_values.get("after_install"), "pos_next.install.after_install")
		self.assertEqual(hook_values.get("after_sync"), "pos_next.install.after_sync")
		self.assertEqual(hook_values.get("after_migrate"), "pos_next.install.after_migrate")

		install_tree = ast.parse((app_dir / "install.py").read_text(encoding="utf-8"))
		functions = {
			node.name: node for node in install_tree.body if isinstance(node, ast.FunctionDef)
		}
		calls_by_hook = {
			hook_name: {
				node.func.id
				for node in ast.walk(functions[hook_name])
				if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
			}
			for hook_name in ("after_install", "after_sync", "after_migrate")
		}

		for setup_function in (
			"ensure_ecf_dependency_setting",
			"ensure_customer_dgii_fields",
			"ensure_dgii_registry_sync_defaults",
			"sync_print_formats",
			"setup_default_print_format",
		):
			with self.subTest(hook="after_install", setup=setup_function):
				self.assertIn(setup_function, calls_by_hook["after_install"])
				self.assertIn(setup_function, calls_by_hook["after_migrate"])
		self.assertNotIn("ensure_dgii_payment_classification_fields", functions)

		self.assertIn("sync_permission_matrix", calls_by_hook["after_sync"])
		self.assertIn("ensure_ecf_dependency_setting", calls_by_hook["after_sync"])
		self.assertIn("sync_permission_matrix", calls_by_hook["after_migrate"])
		self.assertIn("reclaim_pos_settings_doctype", calls_by_hook["after_migrate"])

	def test_install_requires_erpnext_and_does_not_import_custom_docperms_as_fixtures(self):
		app_dir = Path(__file__).parent
		hooks_tree = ast.parse((app_dir / "hooks.py").read_text(encoding="utf-8"))
		hook_values = {}
		for node in hooks_tree.body:
			if isinstance(node, ast.Assign):
				for target in node.targets:
					if isinstance(target, ast.Name) and target.id in {"required_apps", "fixtures"}:
						hook_values[target.id] = ast.literal_eval(node.value)

		self.assertEqual(hook_values.get("required_apps"), ["erpnext"])
		self.assertNotIn(
			"Custom DocPerm",
			[row.get("dt") for row in hook_values.get("fixtures", [])],
		)

	def test_pos_settings_reclaim_guard_only_accepts_erpnext_single(self):
		self.assertTrue(is_legacy_erpnext_pos_settings("Accounts", 1))
		self.assertTrue(is_legacy_erpnext_pos_settings("Accounts", "1"))
		self.assertFalse(is_legacy_erpnext_pos_settings("Accounts", 0))
		self.assertFalse(is_legacy_erpnext_pos_settings("Custom App", 1))

		install_tree = ast.parse((Path(__file__).parent / "install.py").read_text(encoding="utf-8"))
		reclaim = next(
			node
			for node in install_tree.body
			if isinstance(node, ast.FunctionDef) and node.name == "reclaim_pos_settings_doctype"
		)
		guard_index = next(
			index
			for index, node in enumerate(reclaim.body)
			if any(
				isinstance(child, ast.Call)
				and isinstance(child.func, ast.Name)
				and child.func.id == "is_legacy_erpnext_pos_settings"
				for child in ast.walk(node)
			)
		)
		drop_index = next(
			index
			for index, node in enumerate(reclaim.body)
			if any(
				isinstance(child, ast.Call)
				and isinstance(child.func, ast.Attribute)
				and child.func.attr == "sql"
				and any(
					isinstance(argument, ast.Constant)
					and isinstance(argument.value, str)
					and "DROP TABLE" in argument.value
					for argument in child.args
				)
				for child in ast.walk(node)
			)
		)
		self.assertLess(guard_index, drop_index)


if __name__ == "__main__":
	unittest.main()