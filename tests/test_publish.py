import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tools import publish


class ReleaseTests(unittest.TestCase):
    def test_artifacts_have_independent_links_and_checksums(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            for platform, _, pattern, _ in publish.FILES:
                (root / platform).mkdir()
                (root / platform / pattern.replace("*", "test")).write_bytes(platform.encode())
            files = publish.stage(root, root / "release", "test")
            self.assertEqual(len(files), 6)
            self.assertEqual(len({entry["name"] for entry in files}), 6)
            checksums = (root / "release/SHA256SUMS.txt").read_text()
            for item in files[:-1]:
                self.assertIn(f'{item["sha256"]}  {item["name"]}', checksums)
            self.assertIn("windows-x64-pgo.zip", files[0]["name"])

    def test_failed_upload_rolls_back_only_partial_release(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            (root / "a").write_bytes(b"a")
            (root / "b").write_bytes(b"b")
            with patch.object(publish, "api", side_effect=[
                {"id": "new-1"}, {"name": "a", "size": 1},
                RuntimeError("upload failed"), {"success": True},
            ]) as api:
                with self.assertRaises(RuntimeError):
                    publish.upload(root, [{"name": "a"}, {"name": "b"}], "test")
            self.assertEqual(api.call_args_list[-1].args, ("DELETE", "/file/new-1"))

    def test_upload_verifies_sha256_and_list_membership(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            (root / "a").write_bytes(b"a")
            item = {"name": "a", "sha256": "fixture"}
            with patch.object(publish, "api", side_effect=[
                {"id": "new-1"}, {"name": "a", "size": 1, "hash_sha256": "fixture"},
                {"id": "list-1"}, {"files": [{"id": "new-1"}]},
            ]) as api:
                self.assertEqual(publish.upload(root, [item], "test"), "https://pixeldrain.com/l/list-1")
            self.assertEqual(item["url"], "https://pixeldrain.com/u/new-1")
            self.assertEqual(json.loads(api.call_args_list[2].args[2])["files"], [{"id": "new-1"}])


if __name__ == "__main__":
    unittest.main()
