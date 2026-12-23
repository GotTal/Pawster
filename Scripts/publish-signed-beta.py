"""Publish the already-signed build 44 beta. Accept public metadata only, never keys."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import subprocess
import sys
import tempfile
from zipfile import ZipFile

REPO = "GotTal/Pawster"
TAG = "v0.3.2-beta.3"
RELEASE_ID = 494294811
COMMIT = "6b90b023ebfceffa51f71be564d5df1685abf936"
RUN_ID = 51290451624
ARTIFACT = "Pawster-0.3.2-test.44-6b90b02"
IPA = ARTIFACT + ".ipa"
IPA_SHA256 = "e3f11197a4aa78400e80359d8ca11338afe1681ebb0cdc38b7dae2e72b69222c"
FINGERPRINT = "7561047aba5fd9e4039396ce96bd90e02a1deaa6587cd9d9671f1f58896038ac"
METADATA = {IPA + ".sig", "SHA256SUMS", "SHA256SUMS.sig", "release.json"}
SOURCE_FILES = {
    "Pawster-release-signing-cert.pem": "ReleaseSigning/Pawster-release-signing-cert.pem",
    "Pawster-release-public-key.pem": "ReleaseSigning/Pawster-release-public-key.pem",
    "trusted-key.json": "ReleaseSigning/trusted-key.json",
    "release-integrity.py": "Scripts/release-integrity.py",
    "requirements-release.txt": "Scripts/requirements-release.txt",
}


def api(path):
    return json.loads(subprocess.check_output(["gh", "api", f"repos/{REPO}/{path}"], text=True))


def decode_metadata(payload):
    if set(payload) != {"files", "notes_sha256"} or set(payload["files"]) != METADATA:
        raise ValueError("Only the four signed public metadata files and notes digest are accepted.")
    if not re.fullmatch(r"[0-9a-f]{64}", payload["notes_sha256"]):
        raise ValueError("Invalid release-notes digest.")
    result = {}
    for name, value in payload["files"].items():
        if not isinstance(value, str) or len(value) > 32768:
            raise ValueError("Public metadata exceeds the allowed size.")
        result[name] = base64.b64decode(value, validate=True)
    return result


def prepare(payload, artifact, output):
    public = decode_metadata(payload)
    if not artifact.is_file() or artifact.is_symlink():
        raise ValueError("Expected the downloaded IPA artifact.")
    data = artifact.read_bytes()
    if hashlib.sha256(data).hexdigest() != IPA_SHA256:
        raise ValueError("The IPA differs from the verified build 44 artifact.")
    with ZipFile(artifact) as ipa:
        info = plistlib.loads(ipa.read("Payload/Pawster.app/Info.plist"))
    expected = {"CFBundleShortVersionString": "0.3.2", "CFBundleVersion": "44",
                "PawsterBuildChannel": "test", "PawsterSourceRevision": COMMIT,
                "CFBundleIdentifier": "io.github.gottal.wallpapers"}
    if any(info.get(k) != v for k, v in expected.items()):
        raise ValueError("IPA version, channel or source does not match the beta.")
    output.mkdir()
    (output / IPA).write_bytes(data)
    for name, source in SOURCE_FILES.items():
        (output / name).write_bytes(subprocess.check_output(["git", "show", f"{COMMIT}:{source}"]))
    for name, data in public.items():
        (output / name).write_bytes(data)
    subprocess.run([sys.executable, str(output / "release-integrity.py"), "verify",
                    "--folder", str(output), "--certificate", str(output / "Pawster-release-signing-cert.pem"),
                    "--fingerprint", FINGERPRINT], check=True)
    return {p.name: {"size": p.stat().st_size, "digest": "sha256:" + hashlib.sha256(p.read_bytes()).hexdigest()}
            for p in output.iterdir()}


def validate_release(release, notes_digest):
    if (release["tag_name"], release["target_commitish"], release["prerelease"]) != (TAG, COMMIT, True):
        raise ValueError("Release identity changed; refusing publication.")
    if hashlib.sha256(release["body"].rstrip().encode()).hexdigest() != notes_digest:
        raise ValueError("Release notes differ from the reviewed text.")


def validate_assets(release, expected, complete=False):
    assets = {a["name"]: a for a in release["assets"]}
    if len(assets) != len(release["assets"]) or not set(assets) <= set(expected):
        raise ValueError("Unexpected or duplicate release assets.")
    for name, asset in assets.items():
        if asset["state"] != "uploaded" or any(asset.get(k) != v for k, v in expected[name].items()):
            raise ValueError("Existing asset differs; refusing to overwrite: " + name)
    if complete and set(assets) != set(expected):
        raise ValueError("Release asset upload is incomplete.")
    return set(expected) - set(assets)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--metadata-file", type=Path)
    parser.add_argument("--artifact", type=Path)
    parser.add_argument("--prepare-only", action="store_true")
    parser.add_argument("--upload-only", action="store_true", help="Verify and upload assets without publishing the draft.")
    args = parser.parse_args()
    raw = args.metadata_file.read_text() if args.metadata_file else os.environ["PAWSTER_SIGNED_RELEASE_METADATA"]
    if len(raw) > 65536:
        raise ValueError("Public metadata input is too large.")
    payload = json.loads(raw)
    decode_metadata(payload)
    with tempfile.TemporaryDirectory(prefix="pawster-public-beta-") as temp:
        root = Path(temp)
        artifact = args.artifact
        if artifact is None:
            run = api(f"actions/runs/{RUN_ID}")
            if (run["head_sha"], run["conclusion"]) != (COMMIT, "success"):
                raise ValueError("Expected a successful build of the pinned source.")
            downloads = root / "artifact"
            subprocess.run(["gh", "run", "download", str(RUN_ID), "--repo", REPO,
                            "--name", ARTIFACT, "--dir", str(downloads)], check=True)
            artifact = downloads / IPA
        output = root / "public-assets"
        expected = prepare(payload, artifact, output)
        if len(expected) != 10:
            raise ValueError("Expected exactly ten public assets.")
        print("Prepared and verified ten public assets. No private keys were accepted.", flush=True)
        if args.prepare_only:
            return
        ref = api(f"git/ref/tags/{TAG}")["object"]
        if ref["type"] == "tag":
            ref = api("git/tags/" + ref["sha"])["object"]
        if ref["type"] != "commit" or ref["sha"] != COMMIT:
            raise ValueError("The beta tag no longer identifies build 44's source.")
        release = api(f"releases/{RELEASE_ID}")
        validate_release(release, payload["notes_sha256"])
        missing = validate_assets(release, expected)
        if missing:
            if not release["draft"]:
                raise ValueError("Refusing to modify an incomplete published release.")
            subprocess.run(["gh", "release", "upload", TAG, "--repo", REPO,
                            *(str(output / n) for n in sorted(missing))], check=True)
        release = api(f"releases/{RELEASE_ID}")
        validate_release(release, payload["notes_sha256"])
        validate_assets(release, expected, complete=True)
        if args.upload_only:
            print("Verified ten uploaded public assets; release visibility was not changed.")
            return
        if release["draft"]:
            # Keep the validated identity and notes explicit when making the draft public.
            update = root / "publish-release.json"
            update.write_text(json.dumps({"tag_name": TAG, "target_commitish": COMMIT,
                                          "name": release["name"], "body": release["body"],
                                          "draft": False, "prerelease": True, "make_latest": "false"}))
            subprocess.run(["gh", "api", f"repos/{REPO}/releases/{RELEASE_ID}",
                            "--method", "PATCH", "--input", str(update)],
                           stdout=subprocess.DEVNULL, check=True)
        release = api(f"releases/{RELEASE_ID}")
        validate_release(release, payload["notes_sha256"])
        validate_assets(release, expected, complete=True)
        if release["draft"] or api("releases/latest")["tag_name"] == TAG:
            raise ValueError("Expected a published beta that does not replace stable Latest.")
        print("Published verified beta:", release["html_url"])
        summary = os.environ.get("GITHUB_STEP_SUMMARY")
        if summary:
            with Path(summary).open("a") as report:
                report.write(f"Published [{TAG}]({release['html_url']}) with ten verified public assets.\n")


if __name__ == "__main__":
    main()
