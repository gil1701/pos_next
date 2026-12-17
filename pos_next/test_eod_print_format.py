import json
import unittest
from pathlib import Path
from types import SimpleNamespace

from jinja2 import Environment

from pos_next.eod_print_format import strip_eod_report_branding


PRINT_FORMAT_PATH = (
	Path(__file__).parent
	/ "pos_next"
	/ "print_format"
	/ "pos_next_eod_report"
	/ "pos_next_eod_report.json"
)


class TestEODPrintFormat(unittest.TestCase):
	def test_eod_report_does_not_print_pos_next_branding(self):
		html = json.loads(PRINT_FORMAT_PATH.read_text(encoding="utf-8"))["html"]
		html = strip_eod_report_branding(html)

		self.assertNotIn("<div>POS Next</div>", html)
		self.assertNotIn("doc.company or 'POS Next'", html)
		self.assertIn(
			"{%- if 'pos next' not in (doc.pos_profile|string|lower) -%}", html
		)
		self.assertIn("{{ doc.pos_profile }}", html)

		condition_start = html.index(
			"{%- if 'pos next' not in (doc.pos_profile|string|lower) -%}"
		)
		condition_end = html.index("{%- endif -%}", condition_start) + len(
			"{%- endif -%}"
		)
		profile_template = Environment().from_string(html[condition_start:condition_end])
		self.assertEqual(profile_template.render(doc=SimpleNamespace(pos_profile="POS NEXT")), "")
		self.assertIn(
			"LOCAL1",
			profile_template.render(doc=SimpleNamespace(pos_profile="LOCAL1")),
		)


if __name__ == "__main__":
	unittest.main()