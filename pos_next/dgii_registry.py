"""Helpers for importing and searching the official DGII taxpayer list."""

import csv
import io
import itertools
import re
import unicodedata
import zipfile
from datetime import timedelta


HEADER_ALIASES = {
	"tax_id": {
		"cedula",
		"identificacion",
		"numero_rnc",
		"numero_de_rnc",
		"rnc",
		"rnc_cedula",
		"rnc_o_cedula",
		"rnc_contribuyente",
	},
	"legal_name": {
		"contribuyente",
		"nombre",
		"nombre_contribuyente",
		"nombre_o_razon_social",
		"nombre_razon_social",
		"nombre_razon_social_contribuyente",
		"nombre_razon",
		"razon_social",
	},
	"status": {
		"estado",
		"estado_contribuyente",
		"estado_del_contribuyente",
		"estado_rnc",
		"estatus",
		"estatus_contribuyente",
		"status",
	},
	"trade_name": {"nombre_comercial", "nombre_de_comercio", "trade_name"},
	"economic_activity": {
		"actividad_economica",
		"actividad_economica_principal",
		"actividad_principal",
		"economic_activity",
	},
	"business_start_date": {
		"fecha_de_inicio_operaciones",
		"fecha_inicio_de_operaciones",
		"fecha_inicio_operaciones",
		"business_start_date",
	},
	"regime": {"regimen", "regimen_de_pago", "regimen_pago", "regime"},
}


def normalize_tax_id(value):
	"""Return the digits of an RNC/cédula, rejecting non-ASCII digit lookalikes."""
	return re.sub(r"[^0-9]", "", str(value or ""))


def normalize_registry_tax_id(value):
	"""Restore a leading zero omitted by numeric CSV exports of RNC/cédula."""
	tax_id = normalize_tax_id(value)
	if len(tax_id) == 8:
		return tax_id.zfill(9)
	if len(tax_id) == 10:
		return tax_id.zfill(11)
	return tax_id


def normalize_registry_header(value):
	value = unicodedata.normalize("NFKD", str(value or ""))
	value = "".join(character for character in value if not unicodedata.combining(character))
	return re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")


def is_active_taxpayer_status(value):
	return normalize_registry_header(value) in {"a", "activo", "activa", "active", "vigente"}


def should_sync_registry(
	now, last_success_at, next_retry_at, automatic_updates, status, active_job=False
):
	"""Return whether the hourly scheduler should queue or recover a registry update."""
	if not automatic_updates or status == "Pausing":
		return False
	if status in {"Queued", "Downloading", "Importing"}:
		return not active_job
	if next_retry_at:
		return now >= next_retry_at
	return not last_success_at or now - last_success_at >= timedelta(days=1)


def parse_dgii_registry_file(content):
	return list(iter_dgii_registry_records(content))


def parse_dgii_registry_archive(content):
	"""Parse the CSV/TXT member from DGII's downloaded ZIP archive."""
	return list(iter_dgii_registry_archive_records(content))


def iter_dgii_registry_archive_records(content, *, check_duplicates=True):
	"""Yield normalized rows from the largest CSV/TXT member in a DGII ZIP."""
	archive_source = io.BytesIO(content) if isinstance(content, bytes) else content
	try:
		with zipfile.ZipFile(archive_source) as archive:
			members = [
				member
				for member in archive.infolist()
				if not member.is_dir() and member.filename.lower().endswith((".csv", ".txt"))
			]
			if not members:
				raise ValueError("El ZIP de la DGII no contiene ningún archivo CSV o TXT.")

			member = max(
				members,
				key=lambda item: (
					"rnc_contribuyentes" in item.filename.lower(),
					item.file_size,
				),
			)
			with archive.open(member) as registry_file:
				yield from iter_dgii_registry_records(
					registry_file, check_duplicates=check_duplicates
				)
	except zipfile.BadZipFile as error:
		raise ValueError("El archivo descargado de la DGII no es un ZIP válido.") from error


def iter_dgii_registry_records(content, *, check_duplicates=True):
	"""Parse a headered DGII TXT/CSV export into normalized taxpayer records.

	The current DGII download is offered as TXT/CSV and may use different delimiters
	and accents. We intentionally require an explicit RNC, legal-name and status
	column so an incomplete export cannot be treated as an authoritative registry.
	"""
	if hasattr(content, "read"):
		text_stream = _registry_text_stream(content)
	elif isinstance(content, bytes):
		try:
			content = content.decode("utf-8-sig")
		except UnicodeDecodeError:
			content = content.decode("cp1252", errors="replace")
		text_stream = io.StringIO(content)
	else:
		text_stream = io.StringIO(str(content or ""))

	if not text_stream.read(1):
		raise ValueError("El archivo del padrón DGII está vacío.")
	text_stream.seek(0)

	preview_text = text_stream.read(64 * 1024)
	text_stream.seek(0)
	delimiter = _detect_delimiter(preview_text)
	reader = csv.reader(text_stream, delimiter=delimiter)
	preview = list(itertools.islice(reader, 30))
	header_index, columns = _find_header(preview)
	if header_index is None:
		raise ValueError(
			"No se reconocieron las columnas RNC/Cédula, Nombre/Razón Social y Estado en el archivo."
		)

	seen_tax_ids = set()
	record_count = 0
	rows = itertools.chain(preview[header_index + 1 :], reader)
	for row_number, row in enumerate(rows, start=header_index + 2):
		if not row or not any(str(value or "").strip() for value in row):
			continue

		tax_id = normalize_registry_tax_id(_cell(row, columns.get("tax_id")))
		if not tax_id:
			continue
		if len(tax_id) not in {9, 11}:
			raise ValueError(f"El identificador de la fila {row_number} no tiene 9 u 11 dígitos.")

		legal_name = _cell(row, columns.get("legal_name")).strip()
		status = _cell(row, columns.get("status")).strip()
		if not legal_name or not status:
			raise ValueError(f"La fila {row_number} no contiene nombre y estado del contribuyente.")
		if check_duplicates and tax_id in seen_tax_ids:
			raise ValueError(f"El archivo contiene más de un registro para el RNC/Cédula {tax_id}.")

		if check_duplicates:
			seen_tax_ids.add(tax_id)
		record_count += 1
		yield {
			"tax_id": tax_id,
			"legal_name": legal_name,
			"trade_name": _cell(row, columns.get("trade_name")).strip(),
			"status": status,
			"economic_activity": _cell(row, columns.get("economic_activity")).strip(),
			"business_start_date": _cell(row, columns.get("business_start_date")).strip(),
			"regime": _cell(row, columns.get("regime")).strip(),
		}

	if not record_count:
		raise ValueError("No se encontraron contribuyentes válidos en el archivo.")


def _detect_delimiter(content):
	lines = [line for line in itertools.islice(io.StringIO(content), 30) if line.strip()]
	if not lines:
		return ","
	try:
		return csv.Sniffer().sniff("\n".join(lines), delimiters=",;\t|").delimiter
	except csv.Error:
		pass
	return max((",", ";", "\t", "|"), key=lambda delimiter: sum(line.count(delimiter) for line in lines))


def _registry_text_stream(content):
	prefix = content.read(64 * 1024)
	if isinstance(prefix, str):
		return io.StringIO(prefix + content.read())

	try:
		prefix.decode("utf-8-sig")
		encoding = "utf-8-sig"
	except UnicodeDecodeError:
		encoding = "cp1252"

	try:
		content.seek(0)
	except (AttributeError, OSError):
		content = io.BytesIO(prefix + content.read())
	return io.TextIOWrapper(content, encoding=encoding, errors="replace", newline="")


def _find_header(rows):
	for index, row in enumerate(rows[:30]):
		columns = {}
		for position, value in enumerate(row):
			header = normalize_registry_header(value)
			for fieldname, aliases in HEADER_ALIASES.items():
				if header in aliases:
					columns[fieldname] = position
		if {"tax_id", "legal_name", "status"}.issubset(columns):
			return index, columns
	return None, {}


def _cell(row, position):
	if position is None or position >= len(row):
		return ""
	return str(row[position] or "")