import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from release import COMPLETED_JOBS, collect_assets, publish


class ReleaseAssetsTest(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.artifacts = Path(work.name) / "artifacts"
        self.output = Path(work.name) / "release"
        for job, filenames in COMPLETED_JOBS.items():
            directory = self.artifacts / job
            directory.mkdir(parents=True)
            for filename in filenames:
                (directory / filename).write_bytes(filename.encode())

    def test_only_the_six_artifacts_and_checksums_are_accepted(self):
        assets = collect_assets(self.artifacts, self.output)
        self.assertEqual(len(assets), 7)
        self.assertEqual(
            [line.split()[1] for line in assets[-1].read_text().splitlines()],
            [asset.name for asset in assets[:-1]],
        )

    @patch.dict(os.environ, {"GITHUB_REPOSITORY": "codefatherllc/wypas",
                             "GITHUB_REF": "refs/heads/main", "RELEASE_TAG": "v0.4.1",
                             "PRERELEASE": "false"})
    @patch("release.gh")
    def test_unexpected_and_classic_asset_names_are_refused_before_github_calls(self, gh):
        windows = self.artifacts / "client-installers-windows"
        for name in ("wypas-windows.exe", "wypas-macos", "wypas-linux", "unexpected.zip"):
            with self.subTest(name=name):
                asset = windows / name
                asset.write_bytes(b"unexpected")
                try:
                    with self.assertRaisesRegex(ValueError, "unexpected entries"):
                        publish(self.artifacts, self.output)
                finally:
                    asset.unlink()
        gh.assert_not_called()


    @patch("release.gh")
    def test_unverified_installer_artifact_is_refused_before_github_calls(self, gh):
        windows = self.artifacts / "client-installers-windows"
        windows.rename(self.artifacts / "unverified-client-installers-windows")
        with self.assertRaisesRegex(ValueError, "unverified-client-installers-windows"):
            publish(self.artifacts, self.output)
        gh.assert_not_called()


if __name__ == "__main__":
    unittest.main()
