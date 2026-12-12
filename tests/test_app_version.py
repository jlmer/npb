import unittest

from tools import app_version


def body(version):
    return f"notes\n{app_version.marker(version)}"


class AppVersionTests(unittest.TestCase):
    def test_first_build_of_a_series_is_patch_zero(self):
        self.assertEqual(app_version.next_version("1.0", []), "1.0.0")
        self.assertEqual(app_version.next_version("1.0", [None, "no marker"]), "1.0.0")

    def test_each_build_takes_the_next_number(self):
        bodies = [body("1.0.0"), body("1.0.1"), body("1.0.9")]
        self.assertEqual(app_version.next_version("1.0", bodies), "1.0.10")

    def test_changing_major_minor_restarts_the_series(self):
        bodies = [body("1.0.4"), body("1.0.5")]
        self.assertEqual(app_version.next_version("1.1", bodies), "1.1.0")
        self.assertEqual(app_version.next_version("1.1", bodies + [body("1.1.0")]), "1.1.1")
        self.assertEqual(app_version.next_version("1.10", [body("1.1.7")]), "1.10.0")

    def test_release_version_falls_back_to_the_build_id_for_old_releases(self):
        modern = {"tag_name": "nxemup-aaa-bbb-1.1", "body": body("1.0.2")}
        old = {"tag_name": "nxemup-aaa-bbb-1.1", "body": "no marker"}
        self.assertEqual(app_version.release_version(modern), "1.0.2")
        self.assertEqual(app_version.release_version(old), "aaa-bbb-1.1")

    def test_invalid_versions_are_rejected(self):
        with self.assertRaises(ValueError):
            app_version.marker("1.0")
        with self.assertRaises(ValueError):
            app_version.next_version("one", [])


if __name__ == "__main__":
    unittest.main()
