"""Publish the seven approved assets after all three installer checks pass."""

import json
import os
from pathlib import Path
import subprocess
import sys

from bundle import TAG, sha256


COMPLETED_JOBS = {
    "client-installers-windows": ("wypas-setup.exe", "wypas-client-windows-x86_64.zip"),
    "client-installers-macos": ("wypas-setup.dmg", "wypas-client-macos-arm64.zip"),
    "client-installers-linux": ("wypas.AppImage", "wypas-client-linux-x86_64.tar.gz"),
}


def exact_entries(directory, expected):
    entries = {path.name: path for path in directory.iterdir()}
    unexpected = entries.keys() - expected
    missing = expected - entries.keys()
    if unexpected or missing:
        raise ValueError(f"{directory.name} has unexpected entries {sorted(unexpected)} "
                         f"and missing entries {sorted(missing)}")
    if any(path.is_symlink() for path in entries.values()):
        raise ValueError(f"{directory.name} contains a symbolic link")
    return entries


def collect_assets(artifacts, output):
    jobs = exact_entries(artifacts, set(COMPLETED_JOBS))
    assets = []
    for job, filenames in COMPLETED_JOBS.items():
        entries = exact_entries(jobs[job], set(filenames))
        for filename in filenames:
            path = entries[filename]
            if not path.is_file() or path.stat().st_size == 0:
                raise ValueError(f"Expected a non-empty installer or portable archive: {filename}")
            assets.append(path)

    output.mkdir()
    checksums = output / "checksums.txt"
    checksums.write_text(
        "".join(f"{sha256(path)}  {path.name}\n" for path in assets),
        encoding="utf-8",
    )
    return assets + [checksums]


def gh(*arguments):
    return subprocess.check_output(["gh", *arguments], text=True).strip()


def publish(artifacts, output):
    # Fail closed before any GitHub call if an artifact is missing or carries an extra file.
    assets = collect_assets(artifacts, output)
    repository = os.environ["GITHUB_REPOSITORY"]
    tag = os.environ["RELEASE_TAG"]
    if repository != "codefatherllc/wypas" or os.environ["GITHUB_REF"] != "refs/heads/main":
        raise ValueError("Publish from main in codefatherllc/wypas")
    if not TAG.fullmatch(tag):
        raise ValueError("Invalid release tag")
    prerelease = os.environ["PRERELEASE"]
    if prerelease not in ("true", "false"):
        raise ValueError("Invalid prerelease flag")
    if "-" in tag and prerelease != "true":
        raise ValueError("A tag with a prerelease suffix requires prerelease=true")

    endpoint = f"repos/{repository}/releases"
    existing_releases = gh("api", "--paginate", endpoint, "--jq", ".[].tag_name").splitlines()
    if tag in existing_releases:
        raise ValueError(f"A release already exists for {tag}")
    matching_refs = gh("api", f"repos/{repository}/git/matching-refs/tags/{tag}", "--jq", ".[].ref").splitlines()
    if f"refs/tags/{tag}" in matching_refs:
        raise ValueError(f"A Git tag already exists for {tag}")

    draft_id = gh("api", "--method", "POST", endpoint, "-f", f"tag_name={tag}",
                  "-f", f"target_commitish={os.environ['GITHUB_SHA']}",
                  "-f", f"name=Wypas Client {tag}", "-F", "draft=true",
                  "-F", f"prerelease={prerelease}", "--jq", ".id")
    draft = f"{endpoint}/{draft_id}"
    try:
        gh("release", "upload", tag, *(str(path) for path in assets), "--repo", repository)
        uploaded = json.loads(gh("api", f"{draft}/assets"))
        expected = {path.name: f"sha256:{sha256(path)}" for path in assets}
        actual = {asset["name"]: asset["digest"] for asset in uploaded if asset["state"] == "uploaded"}
        if len(uploaded) != len(expected) or actual != expected:
            raise ValueError("Draft release asset names or digests differ from the checked files")

        make_latest = "false" if prerelease == "true" else "true"
        url = gh("api", "--method", "PATCH", draft, "-F", "draft=false",
                 "-f", f"make_latest={make_latest}", "--jq", ".html_url")
        print(url)
    except BaseException:
        # A failed request can have reached GitHub. Delete only our own draft if it is still a draft.
        try:
            if gh("api", draft, "--jq", ".draft") == "true":
                gh("api", "--method", "DELETE", draft)
        except subprocess.CalledProcessError:
            print(f"Could not confirm or clean up draft release {draft_id}", file=sys.stderr)
        raise


if __name__ == "__main__":
    try:
        publish(Path("artifacts"), Path("release"))
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
