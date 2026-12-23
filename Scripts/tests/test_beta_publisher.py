import base64
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("beta_publisher", Path(__file__).parents[1] / "publish-signed-beta.py")
publisher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(publisher)


class BetaPublisherTests(unittest.TestCase):
    def payload(self):
        return {"files": {n: base64.b64encode(b"synthetic public metadata").decode() for n in publisher.METADATA},
                "notes_sha256": hashlib.sha256(b"reviewed notes").hexdigest()}

    def test_private_key_field_cannot_be_dispatched(self):
        payload = self.payload()
        payload["files"]["private-key.pk8.pem"] = base64.b64encode(b"not a real key").decode()
        with self.assertRaisesRegex(ValueError, "Only the four"):
            publisher.decode_metadata(payload)

    def test_malformed_or_oversized_public_metadata_is_rejected(self):
        payload = self.payload()
        name = next(iter(payload["files"]))
        payload["files"][name] = "*invalid base64*"
        with self.assertRaises(ValueError):
            publisher.decode_metadata(payload)
        payload["files"][name] = "A" * 32769
        with self.assertRaisesRegex(ValueError, "allowed size"):
            publisher.decode_metadata(payload)

    def test_wrong_release_source_or_unreviewed_notes_are_rejected(self):
        digest = self.payload()["notes_sha256"]
        release = {"tag_name": publisher.TAG, "target_commitish": publisher.COMMIT,
                   "prerelease": True, "body": "reviewed notes\n"}
        publisher.validate_release(release, digest)
        for key, value in [("tag_name", "v0.3.1"), ("target_commitish", "0" * 40),
                           ("prerelease", False), ("body", "different notes")]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                publisher.validate_release({**release, key: value}, digest)

    def test_different_or_duplicate_remote_assets_are_never_overwritten(self):
        expected = {"file.sig": {"size": 64, "digest": "sha256:" + "a" * 64}}
        asset = {"name": "file.sig", "state": "uploaded", **expected["file.sig"]}
        self.assertEqual(publisher.validate_assets({"assets": [asset]}, expected), set())
        for assets in [[{**asset, "digest": "sha256:" + "b" * 64}], [asset, asset],
                       [{**asset, "state": "starter"}], [{**asset, "name": "unexpected"}]]:
            with self.subTest(assets=assets), self.assertRaises(ValueError):
                publisher.validate_assets({"assets": assets}, expected)

    def test_incomplete_upload_cannot_be_published(self):
        expected = {"file.sig": {"size": 64, "digest": "sha256:" + "a" * 64}}
        self.assertEqual(publisher.validate_assets({"assets": []}, expected), {"file.sig"})
        with self.assertRaisesRegex(ValueError, "incomplete"):
            publisher.validate_assets({"assets": []}, expected, complete=True)

    def test_upload_only_keeps_a_verified_draft_unpublished(self):
        expected = {f"asset{i}.sig": {"size": 64, "digest": "sha256:" + "a" * 64} for i in range(10)}
        release = {"tag_name": publisher.TAG, "target_commitish": publisher.COMMIT,
                   "prerelease": True, "draft": True, "body": "reviewed notes\n",
                   "assets": [{"name": name, "state": "uploaded", **values} for name, values in expected.items()]}
        def api(path):
            if path == "git/ref/tags/" + publisher.TAG:
                return {"object": {"type": "commit", "sha": publisher.COMMIT}}
            if path == f"releases/{publisher.RELEASE_ID}":
                return release
            raise AssertionError("Unexpected remote operation: " + path)
        with tempfile.TemporaryDirectory() as directory:
            metadata = Path(directory) / "metadata.json"
            metadata.write_text(json.dumps(self.payload()))
            with patch.object(publisher, "api", side_effect=api), \
                 patch.object(publisher, "prepare", return_value=expected), \
                 patch.object(publisher.subprocess, "run") as run, \
                 patch("sys.argv", ["publisher", "--metadata-file", str(metadata), "--artifact", "unused.ipa", "--upload-only"]):
                publisher.main()
                run.assert_not_called()
        self.assertTrue(release["draft"])


if __name__ == "__main__":
    unittest.main()
