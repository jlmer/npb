import unittest
from unittest.mock import patch

from tools import private_release


UPSTREAM = "1" * 40
PATCHES = "2" * 64


class PrivateReleaseTests(unittest.TestCase):
    def test_plan_uses_only_complete_published_distribution_releases(self):
        release = {
            "tag_name": "nxemup-test",
            "draft": False,
            "prerelease": False,
            "published_at": "2026-12-11T12:00:00Z",
            "body": private_release.signature(UPSTREAM, PATCHES),
            "assets": [
                {"name": name, "state": "uploaded", "size": 1}
                for name in private_release.asset_names("test")
            ],
        }
        unrelated = dict(release, tag_name="macos-test", published_at="2026-12-12T12:00:00Z", assets=[])
        partial = dict(release, draft=True, published_at="2026-12-13T12:00:00Z", assets=[])
        with patch.object(private_release, "api", return_value=[[unrelated, partial, release]]):
            self.assertFalse(private_release.plan("owner/repo", UPSTREAM, PATCHES, False))
            self.assertTrue(private_release.plan("owner/repo", UPSTREAM, PATCHES, True))
            self.assertTrue(private_release.plan("owner/repo", UPSTREAM, "3" * 64, False))
            release["assets"] = [a for a in release["assets"] if "-windows-" not in a["name"]]
            self.assertTrue(private_release.plan("owner/repo", UPSTREAM, PATCHES, False))

    def test_upload_verification_includes_the_digest(self):
        asset = {"name": "source.tar.gz", "size": 16, "digest": "sha256:expected", "state": "uploaded"}
        expected = {"source.tar.gz": (16, "sha256:expected")}
        private_release.verify_assets([asset], expected)
        with self.assertRaises(RuntimeError):
            private_release.verify_assets([dict(asset, digest="sha256:wrong")], expected)
        with self.assertRaises(RuntimeError):
            private_release.verify_assets([dict(asset, state="starter")], expected)
