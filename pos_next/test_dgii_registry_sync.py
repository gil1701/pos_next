"""Tests for the DGII registry schedule and resumable download behavior."""

import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from pos_next.dgii_registry import should_sync_registry
from pos_next import dgii_registry_sync
from pos_next.dgii_registry_sync import download_archive_to_file


class FakeResponse:
	def __init__(self, content, status, headers):
		self.content = content
		self.status = status
		self.headers = headers

	def __enter__(self):
		return self

	def __exit__(self, *exc):
		return None

	def getcode(self):
		return self.status

	def read(self, size):
		content, self.content = self.content, b""
		return content


class TestDGIIRegistrySchedule(unittest.TestCase):
	def test_daily_schedule_and_hourly_retry(self):
		now = datetime(2026, 12, 1, 12)
		self.assertTrue(should_sync_registry(now, None, None, 1, "Not started"))
		self.assertFalse(
			should_sync_registry(now, now - timedelta(hours=23), None, 1, "Updated")
		)
		self.assertTrue(
			should_sync_registry(now, now - timedelta(days=1), None, 1, "Updated")
		)
		self.assertTrue(
			should_sync_registry(
				now,
				now - timedelta(minutes=10),
				now - timedelta(minutes=1),
				1,
				"Retry scheduled",
			)
		)
		self.assertFalse(
			should_sync_registry(
				now,
				now - timedelta(days=2),
				now + timedelta(minutes=1),
				1,
				"Retry scheduled",
			)
		)
		self.assertFalse(should_sync_registry(now, None, None, 0, "Paused"))
		self.assertFalse(
			should_sync_registry(now, None, None, 1, "Downloading", active_job=True)
		)

	def test_recovers_stale_active_status_when_the_queue_job_is_missing(self):
		now = datetime(2026, 12, 1, 12)
		for status in ("Queued", "Downloading", "Importing"):
			with self.subTest(status=status):
				self.assertTrue(
					should_sync_registry(
						now, None, None, 1, status, active_job=False
					)
				)
				self.assertFalse(
					should_sync_registry(
						now, None, None, 1, status, active_job=True
					)
				)

		self.assertFalse(
			should_sync_registry(now, None, None, 0, "Queued", active_job=False)
		)
		self.assertFalse(
			should_sync_registry(now, None, None, 1, "Pausing", active_job=False)
		)

	def test_manual_download_is_allowed_while_automatic_updates_are_paused(self):
		fake_frappe = SimpleNamespace(only_for=Mock())
		with (
			patch.object(dgii_registry_sync, "frappe", fake_frappe),
			patch.object(dgii_registry_sync, "_can_update_registry", return_value=True, create=True),
			patch.object(
				dgii_registry_sync,
				"_enqueue_dgii_registry_update",
				return_value={"status": "Queued"},
			) as enqueue,
		):
			result = dgii_registry_sync.start_dgii_registry_update()

		self.assertEqual(result["status"], "Queued")
		fake_frappe.only_for.assert_not_called()
		enqueue.assert_called_once_with(force=True)

	def test_manual_download_rejects_users_without_pos_invoice_permission(self):
		fake_frappe = SimpleNamespace(
			PermissionError=PermissionError,
			throw=Mock(side_effect=RuntimeError("permission denied")),
		)
		with (
			patch.object(dgii_registry_sync, "frappe", fake_frappe),
			patch.object(dgii_registry_sync, "_can_update_registry", return_value=False),
			patch.object(dgii_registry_sync, "_", side_effect=lambda message: message),
			patch.object(dgii_registry_sync, "_enqueue_dgii_registry_update") as enqueue,
			self.assertRaisesRegex(RuntimeError, "permission denied"),
		):
			dgii_registry_sync.start_dgii_registry_update()

		fake_frappe.throw.assert_called_once_with(
			"You do not have permission to update the DGII registry.",
			PermissionError,
		)
		enqueue.assert_not_called()


class TestDGIIRegistryDownload(unittest.TestCase):
	def test_resumes_partial_zip_using_range_and_appends(self):
		with tempfile.TemporaryDirectory() as directory:
			path = Path(directory) / "rnc.zip.part"
			path.write_bytes(b"old")
			response = FakeResponse(
				b"new",
				206,
				{"Content-Range": "bytes 3-5/6", "Content-Length": "3"},
			)
			requests = []

			def opener(request, timeout):
				requests.append(request)
				return response

			paused = download_archive_to_file(path, opener=opener)
			self.assertFalse(paused)
			self.assertEqual(path.read_bytes(), b"oldnew")
			self.assertEqual(requests[0].get_header("Range"), "bytes=3-")

	def test_restarts_from_zero_when_server_ignores_range(self):
		with tempfile.TemporaryDirectory() as directory:
			path = Path(directory) / "rnc.zip.part"
			path.write_bytes(b"partial")
			response = FakeResponse(b"complete", 200, {"Content-Length": "8"})

			download_archive_to_file(path, opener=lambda *args, **kwargs: response)
			self.assertEqual(path.read_bytes(), b"complete")

	def test_pause_keeps_downloaded_partial_for_resume(self):
		with tempfile.TemporaryDirectory() as directory:
			path = Path(directory) / "rnc.zip.part"
			response = FakeResponse(b"first chunk", 200, {"Content-Length": "11"})
			checks = iter([False, False, True])

			paused = download_archive_to_file(
				path,
				pause_requested=lambda: next(checks),
				opener=lambda *args, **kwargs: response,
			)
			self.assertTrue(paused)
			self.assertEqual(path.read_bytes(), b"first chunk")


if __name__ == "__main__":
	unittest.main()