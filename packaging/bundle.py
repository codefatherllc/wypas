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
from urllib.parse import quote, urlsplit
import zipfile


PLATFORMS = {
    "windows": ("x86_64", ".zip"),
    "macos": ("arm64", ".zip"),
    "linux": ("x86_64", ".tar.gz"),
}
FRAMEWORK = "codefatherllc/wypas-framework"
PRODUCTION = "https://wypas.eu"
APPEARANCE_ORIGIN = f"{PRODUCTION}/appearances/v1"
APPEARANCE_CATALOG = f"{PRODUCTION}/creator/api/appearance-catalog"
FRAMEWORK_COMMIT = "framework-commit"
TAG = re.compile(r"v(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)(?:-[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?")


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def fetch(platform, tag, filenames, destination):
    override = os.environ.get("PLATFORM_RUN", "")
    source_url = os.environ.get("SOURCE_URL", "")
    run_id = override or os.environ.get("FRAMEWORK_RUN", "")
    publishing = os.environ.get("PUBLISH") == "true"
    if source_url:
        if publishing:
            raise ValueError("Publishing requires private framework artifacts")
        url = urlsplit(source_url)
        if url.scheme != "https" or url.netloc.lower() != "wypas.eu" or url.query or url.fragment:
            raise ValueError("source_url must be an HTTPS base URL on wypas.eu without a port")
    if source_url and not override:
        destination.mkdir(parents=True, exist_ok=True)
        for filename in filenames:
            subprocess.run(
                ["curl", "--fail", "--silent", "--show-error", "--location", "--retry", "2",
                 "--proto", "=https", "--max-redirs", "0", "--connect-timeout", "20", "--output",
                 str(destination / filename), f"{source_url.rstrip('/')}/{filename}"],
                check=True,
            )
        (destination / FRAMEWORK_COMMIT).unlink(missing_ok=True)
        return

    if not re.fullmatch(r"[1-9][0-9]*", run_id):
        raise ValueError(f"{platform} needs a numeric framework run ID or a rehearsal URL")
    if not os.environ.get("GH_TOKEN"):
        raise ValueError("RELEASE_TOKEN is required to fetch a private framework run")
    endpoint = f"repos/{FRAMEWORK}/actions/runs/{run_id}"
    try:
        run = json.loads(subprocess.check_output(["gh", "api", endpoint]))
    except subprocess.CalledProcessError as error:
        # On the public runner, expose only status codes from these probes.
        access = []
        for path in ("user", f"repos/{FRAMEWORK}"):
            result = subprocess.run(
                ["gh", "api", "--include", "--silent", path], capture_output=True, text=True,
            )
            status = re.match(r"HTTP/[\d.]+ ([1-5]\d{2})\b", result.stdout)
            access.append(f"GET {path} HTTP {status[1]}" if status else f"GET {path} unavailable")
        raise ValueError(f"RELEASE_TOKEN could not read framework run {run_id} ({', '.join(access)})") from error
    if (run["path"], run["event"], run["conclusion"]) != (
        ".github/workflows/staging-desktop.yml", "workflow_dispatch", "success"
    ):
        raise ValueError("Expected a successful staging-desktop.yml dispatch")
    revision = run["head_sha"]
    if not re.fullmatch(r"[a-f0-9]{40}", revision):
        raise ValueError(f"Framework run {run_id} has an invalid head commit")
    if publishing:
        # A fully qualified tag resolves to its commit, including for annotated tags.
        ref = quote(f"refs/tags/{tag}", safe="")
        tag_commit = subprocess.check_output(
            ["gh", "api", f"repos/{FRAMEWORK}/commits/{ref}", "--jq", ".sha"], text=True
        ).strip()
        if revision != tag_commit:
            raise ValueError(f"Framework run {run_id} at {revision} does not match tag {tag} at {tag_commit}")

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
        destination.mkdir(parents=True, exist_ok=True)
        for filename in filenames:
            shutil.copyfile(Path(download) / filename, destination / filename)
        (destination / FRAMEWORK_COMMIT).write_text(revision + "\n", encoding="utf-8")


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

    bundle = destination / root
    manifest_path = bundle / "bundle-manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    environment = manifest["environment"]
    if (manifest["product"], manifest["releaseVersion"], manifest["platform"], manifest["architecture"],
        environment["siteOrigin"], environment["identitySuffix"]) != (
        "client", tag, platform, PLATFORMS[platform][0], PRODUCTION, "prod"
    ):
        raise ValueError("Bundle manifest does not describe the requested production client")
    appearance = manifest["appearanceContent"]
    if (appearance["contentOrigin"], appearance["catalog"]) != (APPEARANCE_ORIGIN, APPEARANCE_CATALOG):
        raise ValueError("Bundle manifest does not declare the production appearance endpoints")

    commit_file = archive.with_name(FRAMEWORK_COMMIT)
    if commit_file.exists():
        revision = commit_file.read_text(encoding="utf-8").strip()
        if not re.fullmatch(r"[a-f0-9]{40}", revision) or manifest["components"]["wypas-framework"] != revision:
            raise ValueError("Bundle framework commit does not match framework-commit")
    elif os.environ.get("PUBLISH") == "true":
        raise ValueError("Publishing requires a framework-commit file")

    files = {path.relative_to(bundle).as_posix(): path for path in bundle.rglob("*")
             if path != manifest_path and path.is_file()}
    expected_files = manifest["files"]
    if not isinstance(expected_files, dict) or expected_files.keys() != files.keys():
        raise ValueError("Bundle manifest file list does not match the extracted files")
    for name, path in files.items():
        if sha256(path) != expected_files[name]:
            raise ValueError(f"Bundle manifest SHA-256 mismatch for {name}")
    print(f"Verified {archive.name} and {len(files)} files against its production manifest")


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
            fetch(args.platform, args.tag, filenames, args.directory)
        else:
            unpack(args.platform, args.tag, *(args.directory / name for name in filenames),
                   args.destination, root)
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
