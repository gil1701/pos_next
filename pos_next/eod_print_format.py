EOD_PROFILE_ROW = (
	'<div class="eod-row"><span class="label">Perfil</span>'
	'<span class="value">{{ doc.pos_profile }}</span></div>'
)


def strip_eod_report_branding(html: str) -> str:
	html = html.replace("{{ doc.company or 'POS Next' }}", "{{ doc.company or '' }}")
	html = html.replace("\t\t<div>POS Next</div>\n", "")

	branded_profile_row = (
		"{%- if 'pos next' not in (doc.pos_profile|string|lower) -%}"
		+ EOD_PROFILE_ROW
		+ "{%- endif -%}"
	)
	return html.replace(EOD_PROFILE_ROW, branded_profile_row, 1)