"""Verify owner-signed stable-release metadata before trusting its source or run.

Actions receives public files only. The original key stays outside Git and CI.
"""
import argparse
import base64
import hashlib
import importlib.util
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
VERSION = "0.3.2"
TAG = "v" + VERSION
ARTIFACT = "Pawster-" + VERSION
IPA = ARTIFACT + ".ipa"
SOURCE_ARCHIVE = ARTIFACT + "-source.tar.gz"
FINGERPRINT = "7561047aba5fd9e4039396ce96bd90e02a1deaa6587cd9d9671f1f58896038ac"
ROOT = Path(__file__).resolve().parents[1]
METADATA = {IPA + ".sig", "SHA256SUMS", "SHA256SUMS.sig", "release.json"}
SOURCE_FILES = {
    "Pawster-release-signing-cert.pem": "ReleaseSigning/Pawster-release-signing-cert.pem",
    "Pawster-release-public-key.pem": "ReleaseSigning/Pawster-release-public-key.pem",
    "trusted-key.json": "ReleaseSigning/trusted-key.json",
    "release-integrity.py": "Scripts/release-integrity.py",
    "requirements-release.txt": "Scripts/requirements-release.txt",
    "VERIFYING.md": "Docs/VERIFYING_RELEASES.md",
}
PAYLOAD_FILES = set(SOURCE_FILES) | {IPA, IPA + ".sig", SOURCE_ARCHIVE, "release.json"}
module = importlib.util.spec_from_file_location("stable_release_integrity", ROOT / "Scripts/release-integrity.py")
integrity = importlib.util.module_from_spec(module)
module.loader.exec_module(integrity)


def api(path):
    return json.loads(subprocess.check_output(["gh", "api", f"repos/{REPO}/{path}"], text=True))


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def decode_metadata(payload):
    if set(payload) != {"files", "notes_sha256"} or set(payload["files"]) != METADATA:
        raise ValueError("Only the four public metadata files and notes digest are accepted.")
    if not re.fullmatch(r"[0-9a-f]{64}", payload["notes_sha256"]):
        raise ValueError("Invalid release-notes digest.")
    result = {}
    for name, value in payload["files"].items():
        if not isinstance(value, str) or len(value) > 32768:
            raise ValueError("Public metadata exceeds the allowed size.")
        result[name] = base64.b64decode(value, validate=True)
    return result


def verified_spec(payload):
    public = decode_metadata(payload)
    cert = integrity.trusted_certificate(ROOT / "ReleaseSigning/Pawster-release-signing-cert.pem", FINGERPRINT)
    cert.public_key().verify(public["SHA256SUMS.sig"], public["SHA256SUMS"])
    # read_manifest returns (digest, name); normalize without accepting extra files.
    hashes = {name: digest for digest, name in integrity.read_manifest(public["SHA256SUMS"])}
    if set(hashes) != PAYLOAD_FILES:
        raise ValueError("Signed manifest does not identify the exact stable-release files.")
    for name in ("release.json", IPA + ".sig"):
        if sha256(public[name]) != hashes[name]:
            raise ValueError("Signed public metadata was modified: " + name)
    spec = json.loads(public["release.json"])
    if type(spec["schema_version"]) is not int or (spec["schema_version"], spec["version"], spec["channel"], spec["source_branch"]) != (1, VERSION, "release", "main"):
        raise ValueError("Expected a stable main-branch release.")
    if not re.fullmatch(r"[0-9a-f]{40}", spec["source_commit"]) or not re.fullmatch(r"[1-9][0-9]*", spec["build"]):
        raise ValueError("Invalid signed source or build.")
    if any(type(spec[k]) is not int or spec[k] <= 0 for k in ("build_run_id", "artifact_id")):
        raise ValueError("Invalid signed build-run or artifact identity.")
    if spec["repository"] != REPO or spec["build_run"] != f"https://github.com/{REPO}/actions/runs/{spec['build_run_id']}":
        raise ValueError("Wrong signed build origin.")
    if not re.fullmatch(r"[0-9a-f]{64}", spec["artifact_archive_sha256"]):
        raise ValueError("Invalid artifact archive digest.")
    for key, filename in (("ipa", IPA), ("source_archive", SOURCE_ARCHIVE)):
        item = spec[key]
        if item["filename"] != filename or item["sha256"] != hashes[filename] or type(item["size_bytes"]) is not int or item["size_bytes"] <= 0:
            raise ValueError("Wrong signed package identity: " + key)
    return spec, public


def validate_run(spec, run):
    expected = (spec["source_commit"], "main", int(spec["build"]), "success", ".github/workflows/build.yml")
    actual = (run["head_sha"], run["head_branch"], run["run_number"], run["conclusion"], run["path"])
    if actual != expected or run.get("event") not in ("push", "workflow_dispatch"):
        raise ValueError("The signed source must have a successful native main build.")


def prepare(spec, public, artifact, output):
    source = artifact.parent / SOURCE_ARCHIVE
    for file, key in ((artifact, "ipa"), (source, "source_archive")):
        if not file.is_file() or file.is_symlink() or file.stat().st_size != spec[key]["size_bytes"] or sha256(file.read_bytes()) != spec[key]["sha256"]:
            raise ValueError("Missing or modified package: " + key)
    with ZipFile(artifact) as ipa:
        info = plistlib.loads(ipa.read("Payload/Pawster.app/Info.plist"))
    wanted = {"CFBundleShortVersionString": VERSION, "CFBundleVersion": spec["build"],
              "PawsterBuildChannel": "release", "PawsterSourceRevision": spec["source_commit"],
              "CFBundleIdentifier": "io.github.gottal.wallpapers", "CFBundleDisplayName": "Pawster"}
    if any(info.get(k) != v for k, v in wanted.items()):
        raise ValueError("IPA does not match the stable release metadata.")
    output.mkdir()
    (output / IPA).write_bytes(artifact.read_bytes())
    (output / SOURCE_ARCHIVE).write_bytes(source.read_bytes())
    for name, path in SOURCE_FILES.items():
        (output / name).write_bytes(subprocess.check_output(["git", "show", f"{spec['source_commit']}:{path}"]))
    for name, data in public.items():
        (output / name).write_bytes(data)
    integrity.verify_release(output, output / "Pawster-release-signing-cert.pem", FINGERPRINT)
    return {p.name: {"size": p.stat().st_size, "digest": "sha256:" + sha256(p.read_bytes())} for p in output.iterdir()}


def validate_release(release, spec, notes_digest):
    if (release["tag_name"], release["target_commitish"], release["prerelease"]) != (TAG, spec["source_commit"], False):
        raise ValueError("Stable release identity changed.")
    if sha256(release["body"].rstrip().encode()) != notes_digest:
        raise ValueError("Release notes differ from the reviewed text.")


def validate_assets(release, expected, complete=False):
    assets = {a["name"]: a for a in release["assets"]}
    if len(assets) != len(release["assets"]) or not set(assets) <= set(expected):
        raise ValueError("Unexpected or duplicate release assets.")
    for name, asset in assets.items():
        if asset["state"] != "uploaded" or any(asset.get(k) != v for k, v in expected[name].items()):
            raise ValueError("Refusing to replace a different release asset: " + name)
    if complete and set(assets) != set(expected):
        raise ValueError("Stable asset upload is incomplete.")
    return set(expected) - set(assets)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--metadata-file", type=Path)
    parser.add_argument("--artifact", type=Path)
    parser.add_argument("--prepare-only", action="store_true")
    parser.add_argument("--upload-only", action="store_true")
    args = parser.parse_args()
    raw = args.metadata_file.read_text() if args.metadata_file else os.environ["PAWSTER_SIGNED_RELEASE_METADATA"]
    if len(raw) > 65536:
        raise ValueError("Public metadata input is too large.")
    payload = json.loads(raw)
    spec, public = verified_spec(payload)
    validate_run(spec, api(f"actions/runs/{spec['build_run_id']}"))
    jobs = api(f"actions/runs/{spec['build_run_id']}/jobs")["jobs"]
    if not any(j["name"] == "ios" and j["conclusion"] == "success" for j in jobs):
        raise ValueError("Native iOS validation did not execute successfully.")
    main_sha = api("git/ref/heads/main")["object"]["sha"]
    subprocess.run(["git", "merge-base", "--is-ancestor", spec["source_commit"], main_sha], check=True)
    with tempfile.TemporaryDirectory(prefix="pawster-public-stable-") as temp:
        root = Path(temp)
        artifact = args.artifact
        if artifact is None:
            candidates = api(f"actions/runs/{spec['build_run_id']}/artifacts")["artifacts"]
            matches = [a for a in candidates if a["id"] == spec["artifact_id"] and a["name"] == ARTIFACT and not a["expired"]]
            if len(matches) != 1 or matches[0]["digest"] != "sha256:" + spec["artifact_archive_sha256"]:
                raise ValueError("Wrong or expired signed Actions artifact.")
            downloads = root / "artifact"
            subprocess.run(["gh", "run", "download", str(spec["build_run_id"]), "--repo", REPO, "--name", ARTIFACT, "--dir", str(downloads)], check=True)
            artifact = downloads / IPA
        expected = prepare(spec, public, artifact, root / "public-assets")
        if len(expected) != 12:
            raise ValueError("Expected twelve public stable-release assets.")
        print("Verified twelve public stable-release assets.", flush=True)
        if args.prepare_only:
            return
        ref = api("git/ref/tags/" + TAG)["object"]
        if ref["type"] == "tag":
            ref = api("git/tags/" + ref["sha"])["object"]
        if ref["type"] != "commit" or ref["sha"] != spec["source_commit"]:
            raise ValueError("Stable tag does not identify the signed build source.")
        # The tag lookup excludes unpublished drafts, so locate the exact draft via the list.
        releases = api("releases?per_page=100")
        matches = [r for r in releases if r["tag_name"] == TAG]
        if len(matches) != 1:
            raise ValueError("Expected exactly one stable release or draft.")
        release = matches[0]
        validate_release(release, spec, payload["notes_sha256"])
        missing = validate_assets(release, expected)
        if missing:
            if not release["draft"]:
                raise ValueError("Refusing to modify an incomplete published release.")
            subprocess.run(["gh", "release", "upload", TAG, "--repo", REPO, *(str(root / "public-assets" / name) for name in sorted(missing))], check=True)
        release = api(f"releases/{release['id']}")
        validate_release(release, spec, payload["notes_sha256"])
        validate_assets(release, expected, complete=True)
        if args.upload_only:
            print("Verified stable attachments; release visibility was not changed.")
            return
        if release["draft"]:
            update = root / "publish-stable.json"
            update.write_text(json.dumps({"tag_name": TAG, "target_commitish": spec["source_commit"], "name": release["name"], "body": release["body"], "draft": False, "prerelease": False, "make_latest": "true"}))
            subprocess.run(["gh", "api", f"repos/{REPO}/releases/{release['id']}", "--method", "PATCH", "--input", str(update)], stdout=subprocess.DEVNULL, check=True)
        release = api(f"releases/{release['id']}")
        validate_release(release, spec, payload["notes_sha256"])
        validate_assets(release, expected, complete=True)
        if release["draft"] or api("releases/latest")["tag_name"] != TAG:
            raise ValueError("Expected the published stable release to be Latest.")
        print("Published verified stable release:", release["html_url"])


if __name__ == "__main__":
    main()
