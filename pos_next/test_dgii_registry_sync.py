"""Tests for the DGII registry schedule and resumable download behavior."""

import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from pos_next.dgii_registry import should_sync_registry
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
		self.assertFalse(should_sync_registry(now, None, None, 1, "Downloading"))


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