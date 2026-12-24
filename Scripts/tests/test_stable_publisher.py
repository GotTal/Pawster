import base64
import hashlib
import importlib.util
import json
from pathlib import Path
import plistlib
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

module = importlib.util.spec_from_file_location("stable_publisher", Path(__file__).parents[1] / "publish-signed-release.py")
publisher = importlib.util.module_from_spec(module)
module.loader.exec_module(publisher)


class StablePublisherTests(unittest.TestCase):
    def setUp(self):
        self.key = Ed25519PrivateKey.generate()
        self.cert = SimpleNamespace(public_key=lambda: self.key.public_key())

    def payload(self, **changes):
        spec = {"schema_version": 1, "version": publisher.VERSION, "channel": "release", "source_branch": "main",
                "source_commit": "a" * 40, "build": "100", "build_run_id": 1000, "artifact_id": 2000,
                "repository": publisher.REPO, "build_run": f"https://github.com/{publisher.REPO}/actions/runs/1000",
                "artifact_archive_sha256": "b" * 64,
                "ipa": {"filename": publisher.IPA, "sha256": "c" * 64, "size_bytes": 100},
                "source_archive": {"filename": publisher.SOURCE_ARCHIVE, "sha256": "c" * 64, "size_bytes": 100}}
        spec.update(changes)
        public = {"release.json": json.dumps(spec).encode(), publisher.IPA + ".sig": self.key.sign(b"synthetic IPA")}
        hashes = {name: hashlib.sha256(public[name]).hexdigest() if name in public else "c" * 64 for name in publisher.PAYLOAD_FILES}
        manifest = "".join(f"{hashes[name]}  {name}\n" for name in sorted(hashes)).encode()
        public.update({"SHA256SUMS": manifest, "SHA256SUMS.sig": self.key.sign(manifest)})
        return {"files": {name: base64.b64encode(data).decode() for name, data in public.items()},
                "notes_sha256": hashlib.sha256(b"reviewed notes").hexdigest()}

    def load(self, payload):
        with patch.object(publisher.integrity, "trusted_certificate", return_value=self.cert):
            return publisher.verified_spec(payload)

    def test_authentic_metadata_binds_the_stable_main_build(self):
        spec, public = self.load(self.payload())
        self.assertEqual(spec["channel"], "release")
        self.assertEqual(spec["source_branch"], "main")
        self.assertEqual(set(public), publisher.METADATA)

    def test_private_or_extra_files_are_not_accepted(self):
        payload = self.payload()
        payload["files"]["private-key.pk8.pem"] = base64.b64encode(b"synthetic forbidden field").decode()
        with self.assertRaisesRegex(ValueError, "Only the four"):
            self.load(payload)

    def test_modified_release_json_is_rejected_before_source_is_trusted(self):
        payload = self.payload()
        payload["files"]["release.json"] = base64.b64encode(b'{"source_commit":"changed"}').decode()
        with self.assertRaisesRegex(ValueError, "modified"):
            self.load(payload)

    def test_modified_manifest_signature_is_rejected(self):
        payload = self.payload()
        payload["files"]["SHA256SUMS.sig"] = base64.b64encode(b"x" * 64).decode()
        with self.assertRaises(InvalidSignature):
            self.load(payload)

    def test_even_signed_beta_or_nonmain_metadata_cannot_be_promoted(self):
        for changes in ({"channel": "test"}, {"source_branch": "testing/example"}, {"version": "0.3.1"}):
            with self.subTest(changes=changes), self.assertRaisesRegex(ValueError, "stable main"):
                self.load(self.payload(**changes))

    def test_signed_package_names_and_hashes_must_match_the_manifest(self):
        for changes in ({"filename": "wrong.ipa", "sha256": "c" * 64, "size_bytes": 100},
                        {"filename": publisher.IPA, "sha256": "d" * 64, "size_bytes": 100}):
            with self.subTest(changes=changes), self.assertRaisesRegex(ValueError, "package identity"):
                self.load(self.payload(ipa=changes))

    def test_failed_or_mismatched_ci_runs_cannot_establish_a_release(self):
        spec, _ = self.load(self.payload())
        run = {"head_sha": spec["source_commit"], "head_branch": "main", "run_number": 100,
               "conclusion": "success", "path": ".github/workflows/build.yml", "event": "push"}
        publisher.validate_run(spec, run)
        for field, value in [("head_sha", "b" * 40), ("head_branch", "testing/example"), ("run_number", 99),
                             ("conclusion", "failure"), ("path", "unrelated.yml"), ("event", "pull_request")]:
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "successful native main"):
                publisher.validate_run(spec, {**run, field: value})

    def test_stable_release_identity_cannot_be_a_prerelease(self):
        payload = self.payload(); spec, _ = self.load(payload)
        release = {"tag_name": publisher.TAG, "target_commitish": spec["source_commit"], "prerelease": False, "body": "reviewed notes\n"}
        publisher.validate_release(release, spec, payload["notes_sha256"])
        with self.assertRaisesRegex(ValueError, "identity"):
            publisher.validate_release({**release, "prerelease": True}, spec, payload["notes_sha256"])

    def test_renamed_test_ipa_is_rejected_even_when_its_hash_matches(self):
        spec, public = self.load(self.payload())
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory); ipa = folder / publisher.IPA
            info = {"CFBundleShortVersionString": publisher.VERSION, "CFBundleVersion": spec["build"],
                    "PawsterBuildChannel": "test", "PawsterSourceRevision": spec["source_commit"],
                    "CFBundleIdentifier": "io.github.gottal.wallpapers", "CFBundleDisplayName": "Pawster Test"}
            with ZipFile(ipa, "w") as archive:
                archive.writestr("Payload/Pawster.app/Info.plist", plistlib.dumps(info))
            source = folder / publisher.SOURCE_ARCHIVE; source.write_bytes(b"synthetic source")
            for path, key in ((ipa, "ipa"), (source, "source_archive")):
                spec[key].update(size_bytes=path.stat().st_size, sha256=hashlib.sha256(path.read_bytes()).hexdigest())
            with self.assertRaisesRegex(ValueError, "IPA does not match"):
                publisher.prepare(spec, public, ipa, folder / "output")

    def test_existing_different_assets_are_never_overwritten(self):
        expected = {publisher.IPA: {"size": 100, "digest": "sha256:" + "a" * 64}}
        release = {"assets": [{"name": publisher.IPA, "state": "uploaded", "size": 100, "digest": "sha256:" + "b" * 64}]}
        with self.assertRaisesRegex(ValueError, "replace"):
            publisher.validate_assets(release, expected)


if __name__ == "__main__":
    unittest.main()
