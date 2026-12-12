import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
import unittest
import zipfile
from unittest.mock import patch

from tools import public_release as pr


NOW = datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)


def link(days, host="4files"):
    return {"host": host, "label": host, "url": f"https://example.test/{host}", "expires": pr.iso(NOW + timedelta(days=days))}


def entry(tag, days=100, kind="release"):
    return {
        "kind": kind, "tag": tag, "version": tag, "title": tag, "built_at": "2026-12-01T00:00:00+00:00",
        "upstream_commit": "a" * 40,
        "files": [{"platform": "linux", "label": "Linux", "name": "a.tar.gz", "sha256": "0" * 64,
                   "links": [link(days), link(days, "sourceforge")], "torrent": None}],
    }


class FourFilesTests(unittest.TestCase):
    def test_unsupported_extensions_are_zipped_without_changing_supported_ones(self):
        self.assertEqual(pr.upload_name("NXEmuPlus-1-windows-x64-pgo.zip"), "NXEmuPlus-1-windows-x64-pgo.zip")
        self.assertEqual(pr.upload_name("NXEmuPlus-1-android-arm64.apk"), "NXEmuPlus-1-android-arm64.apk")
        self.assertEqual(pr.upload_name("NXEmuPlus-1-macos-arm64.dmg"), "NXEmuPlus-1-macos-arm64.zip")
        self.assertEqual(pr.upload_name("NXEmuPlus-1-source.tar.gz"), "NXEmuPlus-1-source.zip")
        with tempfile.TemporaryDirectory() as work:
            source = Path(work) / "NXEmuPlus-1-linux-x64.tar.gz"
            source.write_bytes(b"payload")
            wrapped = pr.wrap(source, work)
            self.assertEqual(wrapped.name, "NXEmuPlus-1-linux-x64.zip")
            with zipfile.ZipFile(wrapped) as archive:
                self.assertEqual(archive.read(source.name), b"payload")
            apk = Path(work) / "app.apk"
            apk.write_bytes(b"apk")
            self.assertEqual(pr.wrap(apk, work), apk)

    def test_server_errors_are_not_mistaken_for_uploads(self):
        broken = "<b>Fatal error</b>: Uncaught Error: mysqli_stmt::bind_param()"
        with self.assertRaises(RuntimeError):
            pr.parse_upload_response(broken)
        with self.assertRaises(RuntimeError):
            pr.parse_upload_response("not json")

    def setUp(self):
        pr._fourfiles_ok = None

    def test_upload_returns_a_verified_link_and_expiry(self):
        replies = ['<br />Notice\n{"data": [{"id": 77, "url": "https://4-files.ru/file77"}]}',
                   '{"data": {"id": 77, "time_del": 1812380373}}']
        with patch.object(pr, "curl", side_effect=replies):
            result = pr.upload_4files(Path("a.zip"), NOW)
        self.assertEqual(result["url"], "https://4-files.ru/file77")
        self.assertEqual(result["expires"], pr.iso(datetime.fromtimestamp(1812380373, timezone.utc)))

    def test_upload_retries_then_gives_up(self):
        with patch.object(pr, "curl", return_value="Fatal error") as curl, patch.object(pr.time, "sleep"):
            with self.assertRaises(RuntimeError):
                pr.upload_4files(Path("a.zip"), NOW)
        self.assertEqual(curl.call_count, 3)

    def test_missing_expiry_uses_a_conservative_lifetime(self):
        replies = ['{"id": 5}', '{"id": 5}']
        with patch.object(pr, "curl", side_effect=replies):
            result = pr.upload_4files(Path("a.zip"), NOW)
        self.assertEqual(parse(result["expires"]), NOW + pr.FALLBACK_LIFETIME)


def parse(text):
    return pr.parse_time(text)


class StateTests(unittest.TestCase):
    def test_a_build_is_published_once(self):
        state = pr.empty_state()
        self.assertTrue(pr.needs_daily(state, "nxemup-new"))
        state["daily"] = entry("nxemup-new", kind="daily")
        self.assertFalse(pr.needs_daily(state, "nxemup-new"))
        state["release"] = entry("nxemup-promoted")
        self.assertFalse(pr.needs_daily(state, "nxemup-promoted"))
        self.assertFalse(pr.needs_daily(state, None))

    def test_new_release_archives_the_previous_one(self):
        state = pr.empty_state()
        pr.promote(state, entry("one"))
        pr.promote(state, entry("two"))
        pr.promote(state, entry("two"))
        self.assertEqual(state["release"]["tag"], "two")
        self.assertEqual([item["tag"] for item in state["history"]], ["one"])
        for number in range(20):
            pr.promote(state, entry(f"r{number}"))
        self.assertEqual(len(state["history"]), pr.HISTORY_LIMIT)

    def test_links_are_renewed_before_they_expire(self):
        self.assertFalse(pr.expiring(entry("a", days=100), NOW))
        self.assertTrue(pr.expiring(entry("a", days=5), NOW))
        self.assertFalse(pr.expiring(None, NOW))

    def test_expired_archive_links_are_dropped(self):
        state = pr.empty_state()
        state["history"] = [entry("old", days=-1), entry("keep", days=40)]
        state["history"][0]["files"][0]["links"] = [link(-1)]
        pr.prune(state, NOW)
        self.assertEqual([item["tag"] for item in state["history"]], ["keep"])
        state["history"].append(entry("backup", days=-1))
        pr.prune(state, NOW)
        self.assertEqual([item["links"][0]["host"] for item in state["history"][-1]["files"]], ["sourceforge"])

    def test_latest_private_build_ignores_drafts_and_other_tags(self):
        def release(tag, published, **extra):
            return {"tag_name": tag, "draft": False, "prerelease": False, "published_at": published,
                    "body": "<!-- nxemup-version: 0.9.0-dev-881959d -->", **extra}
        old, new = "nxemup-" + "a" * 12 + "-" + "b" * 8 + "-1.1", "nxemup-" + "c" * 12 + "-" + "b" * 8 + "-2.1"
        pages = [[release(old, "2026-12-01T00:00:00Z"), release(new, "2026-12-02T00:00:00Z"),
                  release("macos-" + "d" * 12 + "-" + "e" * 12, "2026-12-09T00:00:00Z", prerelease=True),
                  release("nxemup-" + "f" * 12 + "-" + "b" * 8 + "-3.1", "2026-12-10T00:00:00Z", draft=True)]]
        with patch.object(pr, "github_api", return_value=pages):
            self.assertEqual(pr.latest_private_tag("owner/repo"), new)
        with patch.object(pr, "github_api", return_value=[[]]):
            self.assertIsNone(pr.latest_private_tag("owner/repo"))
        unversioned = [[release(new, "2026-12-03T00:00:00Z", body="old build without a version")]]
        with patch.object(pr, "github_api", return_value=unversioned):
            self.assertIsNone(pr.latest_private_tag("owner/repo"))


class EntryTests(unittest.TestCase):
    def test_entry_lists_files_without_checksums_and_keeps_sourceforge_as_backup(self):
        with tempfile.TemporaryDirectory() as work:
            directory = Path(work)
            (directory / "NXEmuPlus-v-linux-x64.tar.gz").write_bytes(b"linux")
            (directory / "SHA256SUMS.txt").write_text("x")
            metadata = {
                "version": "v", "app_version": "0.9.0-dev-881959d", "build_date": "2026-12-01T00:00:00+00:00", "upstream_commit": "a" * 40,
                "files": [
                    {"platform": "linux", "label": "Linux x64", "name": "NXEmuPlus-v-linux-x64.tar.gz",
                     "sha256": "1" * 64, "url": "https://sf.test/linux", "torrent_url": "https://sf.test/linux.torrent"},
                    {"platform": "checksums", "label": "SHA-256", "name": "SHA256SUMS.txt", "url": "https://sf.test/sums"},
                ],
            }
            with patch.object(pr, "upload_4files", return_value=link(100)):
                release = pr.build_entry("release", "nxemup-v", directory, metadata, "NXEmu+ v", True, NOW)
                daily = pr.build_entry("daily", "nxemup-v", directory, metadata, "Daily", False, NOW)
        item = release["files"][0]
        self.assertEqual([entry["host"] for entry in item["links"]], ["4files", "sourceforge"])
        self.assertEqual(item["torrent"], "https://sf.test/linux.torrent")
        self.assertEqual(item["download_name"], "NXEmuPlus-v-linux-x64.zip")
        self.assertEqual(release["version"], "0.9.0-dev-881959d")
        self.assertEqual(len(release["files"]), 1)
        self.assertEqual([entry["host"] for entry in daily["files"][0]["links"]], ["4files"])
        self.assertNotIn("private", json.dumps(release))


class FallbackTests(unittest.TestCase):
    def test_missing_4files_link_is_retried(self):
        build = entry("a", days=100)
        build["files"][0]["links"] = [link(0, "sourceforge")]
        self.assertTrue(pr.expiring(build, NOW))

    def test_4files_outage_keeps_the_sourceforge_link(self):
        with tempfile.TemporaryDirectory() as work:
            directory = Path(work)
            (directory / "a.apk").write_bytes(b"apk")
            mirrored = [{"name": "a.apk", "links": [link(0, "sourceforge")]}]
            with patch.object(pr, "upload_4files", side_effect=RuntimeError("down")), \
                    patch.object(pr, "fourfiles_available", return_value=True):
                self.assertEqual(pr.upload_files(mirrored, directory, NOW), 1)
                self.assertEqual([item["host"] for item in mirrored[0]["links"]], ["sourceforge"])
                with self.assertRaises(RuntimeError):
                    pr.upload_files([{"name": "a.apk", "links": []}], directory, NOW)

    def test_outage_detected_by_the_probe_skips_big_uploads(self):
        mirrored = [{"name": "a.apk", "links": [link(0, "sourceforge")]}]
        with patch.object(pr, "fourfiles_available", return_value=False), \
                patch.object(pr, "upload_4files") as upload:
            self.assertEqual(pr.upload_files(mirrored, Path("."), NOW), 1)
            with self.assertRaises(RuntimeError):
                pr.upload_files([{"name": "a.apk", "links": []}], Path("."), NOW)
        upload.assert_not_called()

    def test_nightly_points_at_the_sourceforge_mirror(self):
        metadata = {"files": [{"name": "NXemuPlus-v-linux-x64.tar.gz", "url": "https://github.com/private",
                               "torrent_url": "x"}]}
        pr.sourceforge_urls(metadata, "nxemup-tag")
        self.assertEqual(metadata["files"][0]["url"],
                         "https://downloads.sourceforge.net/project/nxemuplus/nxemup-tag/NXemuPlus-v-linux-x64.tar.gz")
        self.assertNotIn("torrent_url", metadata["files"][0])

    def test_sourceforge_is_skipped_without_a_key(self):
        with patch.dict(pr.os.environ, {}, clear=True), patch.object(pr.subprocess, "run") as run:
            self.assertFalse(pr.upload_sourceforge(Path("."), "nxemup-tag"))
        run.assert_not_called()


class TuqoTests(unittest.TestCase):
    sites = [{"id": "1", "name": "NXEmu+ downloads", "subdomain": "nxemup"}, {"id": "2", "name": "Blog", "subdomain": "blog"}]

    def test_site_selection(self):
        self.assertEqual(pr.choose_site(self.sites)["id"], "1")
        self.assertEqual(pr.choose_site(self.sites, "2")["id"], "2")
        self.assertEqual(pr.choose_site(self.sites[1:])["id"], "2")
        with self.assertRaises(RuntimeError):
            pr.choose_site(self.sites, "3")
        with self.assertRaises(RuntimeError):
            pr.choose_site([])
        with self.assertRaises(RuntimeError):
            pr.choose_site([{"id": "1", "name": "a", "subdomain": "a"}, {"id": "2", "name": "b", "subdomain": "b"}])

    def test_site_archive_contains_the_page_and_state(self):
        import tarfile
        archive = pr.archive_site(pr.SITE)
        try:
            with tarfile.open(archive) as bundle:
                names = set(bundle.getnames())
        finally:
            archive.unlink()
        self.assertTrue({"index.html", "style.css", "downloads.js", "data.json"} <= names)

    def test_site_digest_changes_with_any_site_file(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            (root / "index.html").write_text('<link href="style.css"><script src="downloads.js">')
            first = pr.site_digest(root)
            (root / pr.DIGEST_FILE).write_text(first)
            self.assertEqual(pr.site_digest(root), first)
            (root / "index.html").write_text("b")
            self.assertNotEqual(pr.site_digest(root), first)
            (root / "index.html").write_text('<link href="style.css"><script src="downloads.js">')
            archive = pr.archive_site(root, "abcdef0123456789")
        try:
            import tarfile
            with tarfile.open(archive) as bundle:
                self.assertEqual(bundle.extractfile(pr.DIGEST_FILE).read(), b"abcdef0123456789\n")
                page = bundle.extractfile("index.html").read().decode()
                self.assertIn('"style.css?v=abcdef012345"', page)
                self.assertIn('"downloads.js?v=abcdef012345"', page)
        finally:
            archive.unlink()

    def test_initial_state_is_valid(self):
        state = pr.load_state()
        self.assertEqual(state["schema"], pr.SCHEMA)
        self.assertEqual(state["history"], [])


if __name__ == "__main__":
    unittest.main()
