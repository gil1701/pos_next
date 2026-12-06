import ast
import unittest
from pathlib import Path


class TestBenchSetupMetadata(unittest.TestCase):
	def test_legacy_bench_can_read_the_python_package_name(self):
		setup_path = Path(__file__).resolve().parents[1] / "setup.py"
		setup_source = setup_path.read_text(encoding="utf-8")
		tree = ast.parse(setup_source)

		package_name = None
		for node in tree.body:
			if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
				call = node.value
				if getattr(call.func, "id", None) == "setup":
					for keyword in call.keywords:
						if keyword.arg == "name" and isinstance(keyword.value, ast.Constant):
							package_name = keyword.value.value
							break

		self.assertEqual(package_name, "pos_next")


if __name__ == "__main__":
	unittest.main()