from pathlib import Path
import subprocess
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "tools/apply-patches.sh"


class PatchApplicationTests(unittest.TestCase):
    def apply_to_updated_source(self, upstream, replacement):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)

            def git(*args):
                return subprocess.check_output(["git", "-C", work, *args], text=True)

            git("init", "--quiet")
            git("config", "user.name", "Patch test")
            git("config", "user.email", "patch-test@example.invalid")
            git("config", "core.autocrlf", "false")
            source = root / "source.txt"
            original = "first\nold context\nseparator\nold feature\nlast\n"
            source.write_text(original)
            git("add", "source.txt")
            git("commit", "--quiet", "-m", "Original upstream")
            source.write_text(original.replace("old feature", "new feature"))
            patch = root / "change.patch"
            patch.write_text(git("diff", "--full-index"))
            source.write_text(original.replace(upstream, replacement))
            git("commit", "--quiet", "-am", "Updated upstream")
            result = subprocess.run(["bash", SCRIPT, patch], cwd=root, capture_output=True, text=True)
            return result, source.read_text()

    def test_merges_independent_context_change(self):
        result, source = self.apply_to_updated_source("old context", "new context")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("three-way", result.stdout)
        self.assertIn("new context\nseparator\nnew feature", source)

    def test_overlapping_change_stops_the_build(self):
        result, _ = self.apply_to_updated_source("old feature", "upstream feature")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("needs review", result.stderr)

class PatchContentTests(unittest.TestCase):
    def test_patches_do_not_need_rtti(self):
        # NXEmu builds with /GR- on Windows: dynamic_cast, dynamic_pointer_cast and typeid fail to compile.
        patches = Path(__file__).resolve().parents[1] / "patches"
        for patch in patches.glob("*.patch"):
            for number, line in enumerate(patch.read_text(encoding="utf-8").splitlines(), 1):
                if line.startswith("+") and not line.startswith("+++"):
                    code = line.split("//")[0]
                    for banned in ("dynamic_cast", "dynamic_pointer_cast", "typeid("):
                        self.assertNotIn(banned, code, f"{patch.name}:{number} needs RTTI")


