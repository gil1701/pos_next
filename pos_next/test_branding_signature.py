import unittest

from pos_next.branding import ensure_encrypted_signature


class FakeBrandingDocument:
	def __init__(self, encrypted_signature=""):
		self.encrypted_signature = encrypted_signature
		self.save_count = 0

	def save(self, ignore_permissions=False):
		self.save_count += 1
		self.encrypted_signature = "generated-signature"


class TestBrandingSignature(unittest.TestCase):
	def test_missing_signature_is_generated_and_saved(self):
		doc = FakeBrandingDocument()

		self.assertTrue(ensure_encrypted_signature(doc))
		self.assertEqual(doc.encrypted_signature, "generated-signature")
		self.assertEqual(doc.save_count, 1)

	def test_existing_signature_is_not_regenerated(self):
		doc = FakeBrandingDocument("existing-signature")

		self.assertFalse(ensure_encrypted_signature(doc))
		self.assertEqual(doc.encrypted_signature, "existing-signature")
		self.assertEqual(doc.save_count, 0)

	def test_missing_signature_after_save_is_reported(self):
		doc = FakeBrandingDocument()
		doc.save = lambda ignore_permissions=False: setattr(doc, "save_count", 1)

		with self.assertRaisesRegex(RuntimeError, "signature is still missing"):
			ensure_encrypted_signature(doc)


if __name__ == "__main__":
	unittest.main()