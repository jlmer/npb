import unittest

from tools import app_version

COMMIT = "881959d6509d" + "0" * 28
HEADER = "#define VERSION_MAJOR               0\n#define VERSION_MINOR               9\n#define VERSION_REVISION            0\n"


def body(version):
    return f"notes\n{app_version.marker(version)}"


class AppVersionTests(unittest.TestCase):
    def test_master_builds_are_dev_builds_of_the_source_version(self):
        tags = "d64b21927ba5f0d6bcf41116b0ff00ef42c458db\trefs/tags/0.7.0-589-d64b219\n"
        self.assertEqual(app_version.upstream_version(COMMIT, HEADER, tags), "0.9.0-dev-881959d")

    def test_a_tagged_upstream_release_keeps_the_release_number(self):
        tags = f"{COMMIT}\trefs/tags/0.8.0-700-881959d\n{'1' * 40}\trefs/tags/0.7.0-589-d64b219\n"
        self.assertEqual(app_version.upstream_version(COMMIT, HEADER, tags), "0.8.0")
        peeled = f"{'2' * 40}\trefs/tags/0.8.0-700-881959d\n{COMMIT}\trefs/tags/0.8.0-700-881959d^{{}}\n"
        self.assertEqual(app_version.tagged_version(COMMIT, peeled), "0.8.0")

    def test_unexpected_header_is_rejected(self):
        with self.assertRaises(ValueError):
            app_version.parse_header("#define SOMETHING 1")

    def test_rebuilding_a_commit_with_new_patches_adds_a_revision(self):
        version = "0.9.0-dev-881959d"
        self.assertEqual(app_version.unique_version(version, []), version)
        self.assertEqual(app_version.unique_version(version, [None, "no marker", body("0.9.0-dev-1111111")]), version)
        self.assertEqual(app_version.unique_version(version, [body(version)]), version + "-r2")
        self.assertEqual(app_version.unique_version(version, [body(version), body(version + "-r2")]), version + "-r3")

    def test_release_version_falls_back_to_the_build_id_for_old_releases(self):
        modern = {"tag_name": "nxemup-aaa-bbb-1.1", "body": body("0.9.0-dev-881959d")}
        old = {"tag_name": "nxemup-aaa-bbb-1.1", "body": "no marker"}
        self.assertEqual(app_version.release_version(modern), "0.9.0-dev-881959d")
        self.assertEqual(app_version.release_version(old), "aaa-bbb-1.1")

    def test_invalid_versions_are_rejected(self):
        for value in ("1.0", "one", "0.9.0-dev-XYZ", "0.9.0 beta"):
            with self.assertRaises(ValueError):
                app_version.marker(value)
        self.assertIn("0.8.0", app_version.marker("0.8.0"))


if __name__ == "__main__":
    unittest.main()
