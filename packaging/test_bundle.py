import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from bundle import APPEARANCE_CATALOG, APPEARANCE_ORIGIN, FRAMEWORK_COMMIT, fetch, sha256, unpack


TAG = "v0.4.1"
REVISION = "a" * 40
ROOT = f"wypas-client-{TAG}-windows-x86_64"
FILENAMES = (f"{ROOT}.zip", "SHA256SUMS-windows-x86_64")


class BundleTest(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.inputs = Path(work.name) / "input"
        self.inputs.mkdir()
        self.destination = Path(work.name) / "unpacked"
        self.archive, self.checksums = (self.inputs / name for name in FILENAMES)
        environment = patch.dict(os.environ, {
            "PUBLISH": "false", "FRAMEWORK_RUN": "42", "PLATFORM_RUN": "", "SOURCE_URL": "",
            "GH_TOKEN": "fixture",
        })
        environment.start()
        self.addCleanup(environment.stop)

        self.file = b"client fixture"
        self.manifest = {
            "product": "client",
            "releaseVersion": TAG,
            "platform": "windows",
            "architecture": "x86_64",
            "environment": {"siteOrigin": "https://wypas.eu", "identitySuffix": "prod"},
            "appearanceContent": {"contentOrigin": APPEARANCE_ORIGIN, "catalog": APPEARANCE_CATALOG},
            "components": {"wypas-framework": REVISION},
            "files": {"bin/wypas-client.exe": hashlib.sha256(self.file).hexdigest()},
        }
        self.run = json.dumps({
            "path": ".github/workflows/staging-desktop.yml",
            "event": "workflow_dispatch",
            "conclusion": "success",
            "head_sha": REVISION,
        }).encode()

    def unpack_fixture(self):
        with ZipFile(self.archive, "w") as archive:
            archive.writestr(f"{ROOT}/bundle-manifest.json", json.dumps(self.manifest))
            archive.writestr(f"{ROOT}/bin/wypas-client.exe", self.file)
        self.checksums.write_text(f"{sha256(self.archive)}  {self.archive.name}\n", encoding="utf-8")
        unpack("windows", TAG, self.archive, self.checksums, self.destination, ROOT)

    @patch("bundle.subprocess.run")
    @patch("bundle.subprocess.check_output")
    def test_failed_framework_fetch_reports_only_access_probe_statuses(self, api, probe):
        api.side_effect = subprocess.CalledProcessError(1, ["gh", "api"])
        probe.side_effect = [
            subprocess.CompletedProcess([], 0, "HTTP/2.0 200 OK\nX-Private: fixture\n"),
            subprocess.CompletedProcess([], 1, "HTTP/2.0 404 Not Found\nX-Private: fixture\n"),
        ]
        with self.assertRaises(ValueError) as error:
            fetch("windows", TAG, FILENAMES, self.inputs)
        self.assertEqual(
            str(error.exception),
            "RELEASE_TOKEN could not read framework run 42 "
            "(GET user HTTP 200, GET repos/codefatherllc/wypas-framework HTTP 404)",
        )
        self.assertEqual(probe.call_count, 2)

    @patch.dict(os.environ, {"PUBLISH": "true"})
    @patch("bundle.subprocess.run")
    @patch("bundle.subprocess.check_output")
    def test_publish_fetch_requires_framework_run_commit_to_match_tag(self, api, download):
        api.side_effect = [self.run, "b" * 40]
        with self.assertRaisesRegex(ValueError, "does not match tag"):
            fetch("windows", TAG, FILENAMES, self.inputs)
        api.assert_called_with(
            ["gh", "api", "repos/codefatherllc/wypas-framework/commits/refs%2Ftags%2Fv0.4.1",
             "--jq", ".sha"], text=True
        )
        download.assert_not_called()

    @patch.dict(os.environ, {"PUBLISH": "true"})
    @patch("bundle.subprocess.run")
    @patch("bundle.subprocess.check_output")
    def test_publish_fetch_records_the_verified_framework_commit(self, api, download):
        api.side_effect = [self.run, REVISION + "\n", "wypas-production-windows-1\n"]

        def write_download(arguments, *, check):
            for name in FILENAMES:
                (Path(arguments[-1]) / name).write_bytes(b"fixture")

        download.side_effect = write_download
        fetch("windows", TAG, FILENAMES, self.inputs)
        self.assertEqual((self.inputs / FRAMEWORK_COMMIT).read_text().strip(), REVISION)
        download.assert_called_once()

    def test_unpack_refuses_a_mismatching_manifest_commit(self):
        (self.inputs / FRAMEWORK_COMMIT).write_text("b" * 40, encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "does not match framework-commit"):
            self.unpack_fixture()

    @patch.dict(os.environ, {"PUBLISH": "true"})
    def test_publish_unpack_requires_a_framework_commit_file(self):
        with self.assertRaisesRegex(ValueError, "Publishing requires a framework-commit file"):
            self.unpack_fixture()

    @patch.dict(os.environ, {"PUBLISH": "true"})
    def test_publish_unpack_accepts_the_matching_commit(self):
        (self.inputs / FRAMEWORK_COMMIT).write_text(REVISION, encoding="utf-8")
        self.unpack_fixture()

    @patch("bundle.subprocess.run")
    def test_rehearsal_url_requires_https_and_the_exact_host_without_a_port(self, download):
        for url in ("http://wypas.eu/downloads", "https://wypas.eu:443/downloads",
                    "https://wypas.eu:/downloads", "https://wypas.eu.invalid/downloads",
                    "https://example.invalid", "https://name@wypas.eu"):
            with self.subTest(url=url), patch.dict(os.environ, {"SOURCE_URL": url}):
                with self.assertRaisesRegex(ValueError, "HTTPS base URL on wypas.eu without a port"):
                    fetch("windows", TAG, FILENAMES, self.inputs)
        download.assert_not_called()

    @patch.dict(os.environ, {"PUBLISH": "true", "SOURCE_URL": "https://wypas.eu/downloads"})
    @patch("bundle.subprocess.run")
    @patch("bundle.subprocess.check_output")
    def test_publish_cannot_use_a_public_rehearsal_url(self, api, download):
        with self.assertRaisesRegex(ValueError, "requires private framework artifacts"):
            fetch("windows", TAG, FILENAMES, self.inputs)
        api.assert_not_called()
        download.assert_not_called()

    def test_unpack_checks_appearance_endpoints(self):
        self.manifest["appearanceContent"]["catalog"] = "https://example.invalid/catalog"
        with self.assertRaisesRegex(ValueError, "production appearance endpoints"):
            self.unpack_fixture()

    def test_unpack_detects_an_unlisted_file(self):
        self.manifest["files"].clear()
        with self.assertRaisesRegex(ValueError, "file list does not match"):
            self.unpack_fixture()

    def test_unpack_detects_a_per_file_digest_mismatch_after_archive_verification(self):
        self.file = b"changed client fixture"
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch for bin/wypas-client.exe"):
            self.unpack_fixture()


if __name__ == "__main__":
    unittest.main()
