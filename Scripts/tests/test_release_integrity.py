import importlib.util
from datetime import datetime, timedelta, timezone
import hashlib
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock
from cryptography import x509
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.x509.oid import NameOID

spec = importlib.util.spec_from_file_location("integrity", Path(__file__).parents[1] / "release-integrity.py")
integrity = importlib.util.module_from_spec(spec)
spec.loader.exec_module(integrity)


class ReleaseIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.folder = Path(self.temporary.name)
        self.key = Ed25519PrivateKey.generate()
        now = datetime.now(timezone.utc)
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Test only")])
        self.cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
                     .public_key(self.key.public_key()).serial_number(1)
                     .not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=1))
                     .sign(self.key, None))
        self.certificate = self.folder / "certificate.pem"
        self.certificate.write_bytes(self.cert.public_bytes(serialization.Encoding.PEM))
        self.fingerprint = self.cert.fingerprint(hashes.SHA256()).hex()
        self.ipa = self.folder / "Pawster-0.2.0.ipa"
        self.ipa.write_bytes(b"Synthetic release package, no device operations")
        signature = self.folder / (self.ipa.name + ".sig")
        signature.write_bytes(self.key.sign(self.ipa.read_bytes()))
        entries = [self.certificate, self.ipa, signature]
        manifest = "".join(f"{integrity.file_hash(p)}  {p.name}\n" for p in entries).encode()
        (self.folder / "SHA256SUMS").write_bytes(manifest)
        (self.folder / "SHA256SUMS.sig").write_bytes(self.key.sign(manifest))

    def verify(self):
        integrity.verify_release(self.folder, self.certificate, self.fingerprint)

    def test_authentic_release(self):
        self.verify()

    def test_modified_ipa(self):
        self.ipa.write_bytes(self.ipa.read_bytes() + b"modified")
        with self.assertRaisesRegex(ValueError, "modified"):
            self.verify()

    def test_modified_manifest(self):
        path = self.folder / "SHA256SUMS"
        path.write_bytes(path.read_bytes().replace(b"Pawster", b"pawster"))
        with self.assertRaises(InvalidSignature):
            self.verify()

    def test_replaced_signature(self):
        (self.folder / "SHA256SUMS.sig").write_bytes(b"\0" * 64)
        with self.assertRaises(InvalidSignature):
            self.verify()

    def test_wrong_trust_anchor(self):
        with self.assertRaisesRegex(ValueError, "Untrusted"):
            integrity.verify_release(self.folder, self.certificate, "0" * 64)

    def test_missing_asset(self):
        self.ipa.unlink()
        with self.assertRaisesRegex(ValueError, "Missing"):
            self.verify()

    def test_unsafe_duplicate_or_circular_names(self):
        digest = "0" * 64
        for name in ["../escape", "/absolute", "a/b", "a\\b", "a:b", "..", "SHA256SUMS", "SHA256SUMS.sig"]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                integrity.read_manifest(f"{digest}  {name}\n".encode())
        with self.assertRaises(ValueError):
            integrity.read_manifest(f"{digest}  a\n{digest}  a\n".encode())

    def test_valid_manifest_cannot_bypass_ipa_signature(self):
        signature = self.folder / (self.ipa.name + ".sig")
        signature.write_bytes(b"\0" * 64)
        manifest = "".join(f"{integrity.file_hash(p)}  {p.name}\n" for p in [self.ipa, signature]).encode()
        (self.folder / "SHA256SUMS").write_bytes(manifest)
        (self.folder / "SHA256SUMS.sig").write_bytes(self.key.sign(manifest))
        with self.assertRaises(InvalidSignature):
            self.verify()

    def encrypted_key(self, directory, key=None):
        path = directory / "private-key.pk8.pem"
        encrypted = (key or self.key).private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
            serialization.BestAvailableEncryption(b"synthetic-test-passphrase-only"))
        path.write_bytes(encrypted)
        path.chmod(0o600)
        return path

    def test_dpapi_export_preserves_identity_and_original_blob(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            original = root / "private-key.dpapi"
            original.write_bytes(b"Synthetic DPAPI blob")
            destination = root / "portable" / "private-key.pk8.pem"
            der = self.key.private_bytes(serialization.Encoding.DER, serialization.PrivateFormat.PKCS8,
                                         serialization.NoEncryption())
            with mock.patch.object(integrity, "dpapi", return_value=der) as unwrap:
                integrity.export_key(root, destination, self.certificate, self.fingerprint,
                                     password=b"synthetic-test-passphrase-only")
            unwrap.assert_called_once_with(b"Synthetic DPAPI blob", decrypt=True)
            self.assertTrue(destination.read_bytes().startswith(b"-----BEGIN ENCRYPTED PRIVATE KEY-----"))
            key = integrity.load_signing_key(self.cert, key_file=destination,
                                            password=b"synthetic-test-passphrase-only")
            self.assertEqual(key.public_key(), self.cert.public_key())
            self.assertEqual(original.read_bytes(), b"Synthetic DPAPI blob")
            if os.name != "nt":
                self.assertEqual(destination.stat().st_mode & 0o777, 0o600)
            before = destination.read_bytes()
            with self.assertRaisesRegex(ValueError, "refusing to overwrite"):
                integrity.export_key(root, destination, self.certificate, self.fingerprint,
                                     password=b"synthetic-test-passphrase-only")
            self.assertEqual(destination.read_bytes(), before)

    def test_export_rejects_a_different_dpapi_identity_before_writing(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "private-key.dpapi").write_bytes(b"Synthetic DPAPI blob")
            destination = root / "portable.pem"
            other = Ed25519PrivateKey.generate().private_bytes(
                serialization.Encoding.DER, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
            with mock.patch.object(integrity, "dpapi", return_value=other):
                with self.assertRaisesRegex(ValueError, "does not match"):
                    integrity.export_key(root, destination, self.certificate, self.fingerprint,
                                         password=b"synthetic-test-passphrase-only")
            self.assertFalse(destination.exists())

    def test_portable_key_signs_and_verifies_without_dpapi(self):
        with tempfile.TemporaryDirectory() as temp:
            key_file = self.encrypted_key(Path(temp))
            stage = self.folder / "unsigned"
            stage.mkdir()
            (stage / self.ipa.name).write_bytes(self.ipa.read_bytes())
            with mock.patch.object(integrity, "dpapi", side_effect=AssertionError("must not use DPAPI")):
                integrity.sign_release(stage, None, self.certificate, self.fingerprint,
                                       key_file=key_file, password=b"synthetic-test-passphrase-only")
            integrity.verify_release(stage, self.certificate, self.fingerprint)
            (stage / self.ipa.name).write_bytes(b"modified")
            with self.assertRaisesRegex(ValueError, "modified"):
                integrity.verify_release(stage, self.certificate, self.fingerprint)

    def test_portable_key_rejects_wrong_password_or_wrong_identity(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            path = self.encrypted_key(root)
            with self.assertRaises(ValueError):
                integrity.load_signing_key(self.cert, key_file=path, password=b"wrong-passphrase")
            path = self.encrypted_key(root, Ed25519PrivateKey.generate())
            with self.assertRaisesRegex(ValueError, "does not match"):
                integrity.load_signing_key(self.cert, key_file=path, password=b"synthetic-test-passphrase-only")

    def test_plaintext_private_key_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            path = self.encrypted_key(Path(temp))
            path.write_bytes(self.key.private_bytes(
                serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
            with self.assertRaisesRegex(ValueError, "Only passphrase-encrypted"):
                integrity.load_signing_key(self.cert, key_file=path, password=b"synthetic-test-passphrase-only")

    def test_private_keys_cannot_be_in_git_or_release_directories(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / ".git").mkdir()
            (root / ".git" / "HEAD").write_text("ref: refs/heads/test\n")
            with self.assertRaisesRegex(ValueError, "outside Git"):
                integrity.private_key_path(root / "secret.pem")
        with self.assertRaisesRegex(ValueError, "outside release"):
            integrity.private_key_path(self.folder / "secret.pem", release_folder=self.folder)

    @unittest.skipIf(os.name == "nt", "POSIX file mode check")
    def test_portable_key_requires_owner_only_permissions(self):
        with tempfile.TemporaryDirectory() as temp:
            path = self.encrypted_key(Path(temp))
            path.chmod(0o644)
            with self.assertRaisesRegex(ValueError, "chmod 600"):
                integrity.load_signing_key(self.cert, key_file=path, password=b"synthetic-test-passphrase-only")

    def test_key_sources_must_be_explicit_and_unambiguous(self):
        with self.assertRaisesRegex(ValueError, "exactly one"):
            integrity.load_signing_key(self.cert)
        with self.assertRaisesRegex(ValueError, "exactly one"):
            integrity.load_signing_key(self.cert, key_dir=self.folder, key_file=self.certificate)

    def test_passphrase_requires_private_interactive_input(self):
        with mock.patch.object(integrity.sys.stdin, "isatty", return_value=False), mock.patch.object(integrity.getpass, "getpass") as prompt:
            with self.assertRaisesRegex(ValueError, "interactive terminal"):
                integrity.key_password()
            prompt.assert_not_called()
        with mock.patch.object(integrity.sys.stdin, "isatty", return_value=True):
            with mock.patch.object(integrity.getpass, "getpass", return_value="short"):
                with self.assertRaisesRegex(ValueError, "at least 16"):
                    integrity.key_password(confirm=True)
            with mock.patch.object(integrity.getpass, "getpass", side_effect=["synthetic-test-passphrase-only", "different"]):
                with self.assertRaisesRegex(ValueError, "do not match"):
                    integrity.key_password(confirm=True)


if __name__ == "__main__":
    unittest.main()
