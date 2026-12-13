import re
import unittest
from pathlib import Path


class TestBenchSetupMetadata(unittest.TestCase):
	def test_project_metadata_declares_the_python_package_name(self):
		project_path = Path(__file__).resolve().parents[1] / "pyproject.toml"
		project_source = project_path.read_text(encoding="utf-8").split("[project]", 1)[1]
		project_source = project_source.split("\n[", 1)[0]
		match = re.search(r'(?m)^name\s*=\s*["\']([^"\']+)["\']\s*$', project_source)

		self.assertIsNotNone(match)
		self.assertEqual(match.group(1), "pos_next")


if __name__ == "__main__":
	unittest.main()