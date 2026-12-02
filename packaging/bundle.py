"""Fetch or unpack the production game-client bundle for one platform."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import posixpath
import re
import shutil
import stat
import subprocess
import tarfile
import tempfile
from urllib.parse import urlsplit
import zipfile


PLATFORMS = {
    "windows": ("x86_64", ".zip"),
    "macos": ("arm64", ".zip"),
    "linux": ("x86_64", ".tar.gz"),
}
FRAMEWORK = "codefatherllc/wypas-framework"
PRODUCTION = "https://wypas.eu"
TAG = re.compile(r"v(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)(?:-[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?")


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def fetch(platform, filenames, destination):
    override = os.environ.get("PLATFORM_RUN", "")
    source_url = os.environ.get("SOURCE_URL", "")
    run_id = override or os.environ.get("FRAMEWORK_RUN", "")
    destination.mkdir(parents=True, exist_ok=True)
    if source_url and os.environ.get("PUBLISH") == "true":
        raise ValueError("Publishing requires private framework artifacts")
    if source_url and not override:
        url = urlsplit(source_url)
        if url.scheme != "https" or not url.hostname or url.username is not None or url.query or url.fragment:
            raise ValueError("source_url must be an HTTPS base URL")
        for filename in filenames:
            subprocess.run(
                ["curl", "--fail", "--silent", "--show-error", "--location", "--retry", "2",
                 "--proto", "=https", "--proto-redir", "=https", "--connect-timeout", "20", "--output",
                 str(destination / filename), f"{source_url.rstrip('/')}/{filename}"],
                check=True,
            )
        return

    if not re.fullmatch(r"[1-9][0-9]*", run_id):
        raise ValueError(f"{platform} needs a numeric framework run ID or a rehearsal URL")
    if not os.environ.get("GH_TOKEN"):
        raise ValueError("RELEASE_TOKEN is required to fetch a private framework run")
    endpoint = f"repos/{FRAMEWORK}/actions/runs/{run_id}"
    run = json.loads(subprocess.check_output(["gh", "api", endpoint]))
    if (run["path"], run["event"], run["conclusion"]) != (
        ".github/workflows/staging-desktop.yml", "workflow_dispatch", "success"
    ):
        raise ValueError("Expected a successful staging-desktop.yml dispatch")

    # A rerun of one job can leave the other platforms' newest artifacts on an earlier attempt.
    names = subprocess.check_output(
        ["gh", "api", "--paginate", f"{endpoint}/artifacts",
         "--jq", ".artifacts[] | select(.expired == false) | .name"],
        text=True,
    ).splitlines()
    prefix = f"wypas-production-{platform}-"
    attempts = [int(name[len(prefix):]) for name in names
                if re.fullmatch(rf"{prefix}[1-9][0-9]*", name)]
    if not attempts:
        raise ValueError(f"Framework run {run_id} has no live production artifact for {platform}")
    with tempfile.TemporaryDirectory() as download:
        subprocess.run(
            ["gh", "run", "download", run_id, "--repo", FRAMEWORK,
             "--name", f"{prefix}{max(attempts)}", "--dir", download],
            check=True,
        )
        for filename in filenames:
            shutil.copyfile(Path(download) / filename, destination / filename)


def check_member(name, root):
    parts = name.rstrip("/").split("/")
    if parts[0] != root or any(
        part in ("", ".", "..") or "\\" in part or ":" in part for part in parts
    ):
        raise ValueError(f"Unexpected path in client archive: {name!r}")


def unpack(platform, tag, archive, checksums, destination, root):
    entries = []
    for line in checksums.read_text(encoding="utf-8-sig").splitlines():
        fields = line.split(maxsplit=1)
        if len(fields) == 2 and fields[1].removeprefix("*") == archive.name:
            entries.append(fields[0].lower())
    if len(entries) != 1 or entries[0] != sha256(archive):
        raise ValueError(f"Missing, duplicate, or incorrect SHA-256 for {archive.name}")

    destination.mkdir(parents=True)
    if platform == "linux":
        with tarfile.open(archive, "r:gz") as packed:
            for member in packed.getmembers():
                check_member(member.name, root)
            packed.extractall(destination, filter="data")
    else:
        with zipfile.ZipFile(archive) as packed:
            for member in packed.infolist():
                check_member(member.filename, root)
                if stat.S_ISLNK(member.external_attr >> 16):
                    target = packed.read(member).decode("utf-8")
                    resolved = posixpath.normpath(posixpath.join(posixpath.dirname(member.filename), target))
                    if platform == "windows" or not (resolved == root or resolved.startswith(root + "/")):
                        raise ValueError(f"Unexpected symbolic link in ZIP: {member.filename!r}")
            if platform == "windows":
                packed.extractall(destination)
        if platform == "macos":
            # Use Apple's extractor to preserve the app's executable modes and bundle metadata.
            subprocess.run(["ditto", "-x", "-k", str(archive), str(destination)], check=True)

    manifest = json.loads((destination / root / "bundle-manifest.json").read_text(encoding="utf-8"))
    environment = manifest["environment"]
    if (manifest["product"], manifest["releaseVersion"], manifest["platform"], manifest["architecture"],
        environment["siteOrigin"], environment["identitySuffix"]) != (
        "client", tag, platform, PLATFORMS[platform][0], PRODUCTION, "prod"
    ):
        raise ValueError("Bundle manifest does not describe the requested production client")
    print(f"Verified {archive.name} and its production manifest")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("fetch", "unpack"):
        sub = commands.add_parser(command)
        sub.add_argument("platform", choices=PLATFORMS)
        sub.add_argument("tag")
        sub.add_argument("directory", type=Path)
        if command == "unpack":
            sub.add_argument("destination", type=Path)
    args = parser.parse_args()
    if not TAG.fullmatch(args.tag):
        parser.error("tag must look like v0.4.0 or v0.4.1-rc.1")

    arch, extension = PLATFORMS[args.platform]
    platform_arch = f"{args.platform}-{arch}"
    root = f"wypas-client-{args.tag}-{platform_arch}"
    filenames = (root + extension, "SHA256SUMS-" + platform_arch)
    try:
        if args.command == "fetch":
            fetch(args.platform, filenames, args.directory)
        else:
            unpack(args.platform, args.tag, *(args.directory / name for name in filenames),
                   args.destination, root)
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
