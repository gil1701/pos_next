"""Scheduled download and safe replacement of DGII's official taxpayer registry."""

import os
import shutil
import zipfile
from pathlib import Path
from urllib.request import Request, urlopen

import frappe
from frappe import _
from frappe.utils import add_to_date, cint, get_datetime, now_datetime
from frappe.utils.background_jobs import is_job_enqueued

from pos_next.api.dgii import (
	REGISTRY_DOCTYPE,
	_can_update_registry,
	_replace_taxpayer_registry,
)
from pos_next.dgii_registry import iter_dgii_registry_archive_records, should_sync_registry

DGII_REGISTRY_URL = "https://dgii.gov.do/app/WebApps/Consultas/RNC/RNC_CONTRIBUYENTES.zip"
ARCHIVE_NAME = "RNC_CONTRIBUYENTES.zip"
CHUNK_SIZE = 256 * 1024
MAX_ARCHIVE_SIZE = 1024 * 1024 * 1024
RETRY_HOURS = 1
ACTIVE_STATUSES = {"Queued", "Downloading", "Importing", "Pausing"}
REGISTRY_JOB_ID = "pos_next_dgii_registry_update"


class RegistrySyncPaused(Exception):
	"""Raised inside the import transaction when an administrator pauses the job."""


def schedule_dgii_registry_update():
	"""Queue an initial/daily download or a due retry from the hourly scheduler."""
	if not frappe.db.exists("DocType", REGISTRY_DOCTYPE):
		return

	last_success = frappe.db.get_single_value(REGISTRY_DOCTYPE, "last_success_at")
	next_retry = frappe.db.get_single_value(REGISTRY_DOCTYPE, "next_retry_at")
	last_success = get_datetime(last_success) if last_success else None
	next_retry = get_datetime(next_retry) if next_retry else None
	status = frappe.db.get_single_value(REGISTRY_DOCTYPE, "download_status")
	automatic_updates = cint(frappe.db.get_single_value(REGISTRY_DOCTYPE, "automatic_updates"))
	active_job = is_job_enqueued(REGISTRY_JOB_ID) if status in ACTIVE_STATUSES else False
	if should_sync_registry(
		now_datetime(), last_success, next_retry, automatic_updates, status, active_job
	):
		_enqueue_dgii_registry_update()


@frappe.whitelist()
def start_dgii_registry_update():
	"""Queue an immediate download without enabling recurring automatic updates."""
	if not _can_update_registry():
		frappe.throw(
			_("You do not have permission to update the DGII registry."),
			frappe.PermissionError,
		)
	return _enqueue_dgii_registry_update(force=True)


@frappe.whitelist()
def pause_dgii_registry_updates():
	"""Pause future scheduling and stop an active transfer at its next chunk boundary."""
	frappe.only_for("System Manager")
	_set_pause_flag(True)
	status = frappe.db.get_single_value(REGISTRY_DOCTYPE, "download_status")
	active_job = is_job_enqueued(REGISTRY_JOB_ID)
	_set_registry_values(
		automatic_updates=0,
		download_status="Pausing" if status in ACTIVE_STATUSES and active_job else "Paused",
		next_retry_at=None,
	)
	frappe.db.commit()
	return {"status": "Paused", "message": _("Automatic DGII updates are paused.")}


@frappe.whitelist()
def resume_dgii_registry_updates():
	"""Resume automatic updates and continue an interrupted HTTP range download."""
	frappe.only_for("System Manager")
	status = frappe.db.get_single_value(REGISTRY_DOCTYPE, "download_status")
	if status in ACTIVE_STATUSES and is_job_enqueued(REGISTRY_JOB_ID):
		return {"status": status, "message": _("Wait until the current DGII update has stopped before resuming.")}
	_set_pause_flag(False)
	_set_registry_values(automatic_updates=1, next_retry_at=None)
	frappe.db.commit()
	return _enqueue_dgii_registry_update(force=True)


@frappe.whitelist()
def get_dgii_registry_sync_status():
	"""Return status fields for the System Manager registry form."""
	frappe.only_for("System Manager")
	fields = (
		"automatic_updates",
		"download_status",
		"last_attempt_at",
		"last_success_at",
		"next_retry_at",
		"downloaded_bytes",
		"last_error",
		"downloaded_file",
		"record_count",
	)
	return {fieldname: frappe.db.get_single_value(REGISTRY_DOCTYPE, fieldname) for fieldname in fields}


def _enqueue_dgii_registry_update(force=False):
	status = frappe.db.get_single_value(REGISTRY_DOCTYPE, "download_status")
	if status in ACTIVE_STATUSES and is_job_enqueued(REGISTRY_JOB_ID):
		return {"status": status, "message": _("A DGII registry update is already in progress.")}
	if not force and not cint(frappe.db.get_single_value(REGISTRY_DOCTYPE, "automatic_updates")):
		return {"status": "Paused", "message": _("Automatic DGII updates are paused.")}

	_set_pause_flag(False)
	_set_registry_values(download_status="Queued", last_error="", next_retry_at=None)
	frappe.db.commit()
	try:
		frappe.enqueue(
			"pos_next.dgii_registry_sync.download_and_import_dgii_registry",
			queue="long",
			job_id=REGISTRY_JOB_ID,
			deduplicate=True,
		)
	except Exception as error:
		_set_retry_state(error)
		frappe.db.commit()
		raise
	return {"status": "Queued", "message": _("DGII registry download queued.")}


def download_and_import_dgii_registry():
	"""Download, validate, and transactionally replace the imported DGII registry."""
	if _pause_requested():
		_set_registry_values(download_status="Paused")
		frappe.db.commit()
		return

	part_path = Path(frappe.get_site_path("private", "files", "dgii_rnc.zip.part"))
	part_path.parent.mkdir(parents=True, exist_ok=True)
	attempt_at = now_datetime()
	_set_registry_values(
		download_status="Downloading",
		last_attempt_at=attempt_at,
		last_error="",
		downloaded_bytes=part_path.stat().st_size if part_path.exists() else 0,
	)
	frappe.db.commit()
	archive_temp_path = part_path.with_name(f"{ARCHIVE_NAME}.new")

	try:
		last_progress_write = 0

		def update_progress(downloaded):
			nonlocal last_progress_write
			if downloaded - last_progress_write >= 4 * 1024 * 1024:
				_set_registry_values(downloaded_bytes=downloaded)
				frappe.db.commit()
				last_progress_write = downloaded

		paused = download_archive_to_file(
			part_path,
			pause_requested=_pause_requested,
			progress_callback=update_progress,
		)
		if paused or _pause_requested():
			_set_registry_values(
				download_status="Paused",
				downloaded_bytes=part_path.stat().st_size if part_path.exists() else 0,
			)
			frappe.db.commit()
			return
		_set_registry_values(
			download_status="Importing",
			downloaded_bytes=part_path.stat().st_size,
		)
		frappe.db.commit()

		def check_pause():
			if _pause_requested():
				raise RegistrySyncPaused

		check_pause()
		records = iter_dgii_registry_archive_records(part_path, check_duplicates=False)
		record_count, imported_at = _replace_taxpayer_registry(records, check_pause=check_pause)
		check_pause()

		archive_path = part_path.with_name(ARCHIVE_NAME)
		shutil.copyfile(part_path, archive_temp_path)
		check_pause()
		_set_registry_values(
			downloaded_file=f"private/files/{ARCHIVE_NAME}",
			download_status="Updated",
			last_success_at=imported_at,
			next_retry_at=None,
			last_error="",
			downloaded_bytes=part_path.stat().st_size,
			record_count=record_count,
		)
		frappe.db.commit()
		os.replace(archive_temp_path, archive_path)
		part_path.unlink(missing_ok=True)
	except RegistrySyncPaused:
		frappe.db.rollback()
		archive_temp_path.unlink(missing_ok=True)
		_set_registry_values(
			download_status="Paused",
			downloaded_bytes=part_path.stat().st_size if part_path.exists() else 0,
		)
		frappe.db.commit()
	except Exception as error:
		frappe.db.rollback()
		archive_temp_path.unlink(missing_ok=True)
		_set_retry_state(error)
		frappe.db.commit()
		frappe.log_error(title="DGII Registry Update Failed", message=frappe.get_traceback())


def download_archive_to_file(part_path, pause_requested=None, progress_callback=None, opener=None):
	"""Stream the official ZIP to a private partial file and resume with HTTP Range."""
	part_path = Path(part_path)
	part_path.parent.mkdir(parents=True, exist_ok=True)
	if pause_requested and pause_requested():
		return True

	from urllib.error import HTTPError

	open_url = opener or urlopen
	start = part_path.stat().st_size if part_path.exists() else 0
	if start > MAX_ARCHIVE_SIZE:
		part_path.unlink(missing_ok=True)
		raise ValueError("El archivo de la DGII supera el tamaño máximo permitido.")
	if start and zipfile.is_zipfile(part_path):
		return False
	headers = {"User-Agent": "POS Next DGII registry updater", "Accept": "application/zip"}
	if start:
		headers["Range"] = f"bytes={start}-"
	request = Request(DGII_REGISTRY_URL, headers=headers)

	try:
		response = open_url(request, timeout=60)
	except HTTPError as error:
		if start and error.code == 416:
			part_path.unlink(missing_ok=True)
			return download_archive_to_file(
				part_path,
				pause_requested=pause_requested,
				progress_callback=progress_callback,
				opener=open_url,
			)
		raise

	with response:
		status = getattr(response, "status", response.getcode())
		content_range = response.headers.get("Content-Range", "")
		append = bool(start and status == 206 and content_range.startswith(f"bytes {start}-"))
		if start and status == 206 and not append:
			part_path.unlink(missing_ok=True)
			raise ValueError("El servidor DGII devolvió un rango de descarga inconsistente.")
		mode = "ab" if append else "wb"
		current_size = start if append else 0
		content_length = response.headers.get("Content-Length")
		if content_length and current_size + int(content_length) > MAX_ARCHIVE_SIZE:
			raise ValueError("El archivo de la DGII supera el tamaño máximo permitido.")
		with part_path.open(mode) as output:
			while True:
				if pause_requested and pause_requested():
					return True
				chunk = response.read(CHUNK_SIZE)
				if not chunk:
					break
				current_size += len(chunk)
				if current_size > MAX_ARCHIVE_SIZE:
					raise ValueError("El archivo de la DGII supera el tamaño máximo permitido.")
				output.write(chunk)
				if progress_callback:
					progress_callback(current_size)
	if not part_path.exists() or part_path.stat().st_size == 0:
		raise ValueError("DGII devolvió un archivo vacío.")
	return False


def _pause_requested():
	cached = frappe.cache().get_value(_pause_cache_key())
	if cached is not None:
		return bool(cint(cached))
	return not bool(cint(frappe.db.get_single_value(REGISTRY_DOCTYPE, "automatic_updates")))


def _set_pause_flag(paused):
	frappe.cache().set_value(_pause_cache_key(), int(bool(paused)))


def _pause_cache_key():
	return f"pos_next:dgii_registry:paused:{frappe.local.site}"


def _set_registry_values(**values):
	for fieldname, value in values.items():
		frappe.db.set_single_value(REGISTRY_DOCTYPE, fieldname, value)


def _set_retry_state(error):
	message = str(error).strip() or error.__class__.__name__
	_set_registry_values(
		download_status="Retry scheduled",
		next_retry_at=add_to_date(now_datetime(), hours=RETRY_HOURS),
		last_error=message[:1000],
	)