"""Version numbers and release notes, tried in a throwaway repository."""
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "packaging"))
import release                                                   # noqa: E402


class Release(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = self.tmp.name
        self.git("init", "-q")
        self.commit("Add downloads")

    def git(self, *args):
        subprocess.run(["git", "-C", self.root, "-c", "user.name=T", "-c", "user.email=t@example.com",
                        "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false"] + list(args), check=True)

    def commit(self, message):
        self.git("commit", "-q", "--allow-empty", "-m", message)

    def test_the_bump_decides_which_number_goes_up(self):
        nxt = lambda bump: release.next_version(self.root, bump)        # noqa: E731
        self.assertEqual(nxt("major"), "1.0.0", "the first release")
        self.git("tag", "v1.0.0")
        self.assertEqual(nxt("patch"), "", "already released")
        for tag in ("v1.2.9", "v1.2.10", "vnext"):
            self.git("tag", tag)
        self.commit("Fix it")
        self.assertEqual([nxt(b) for b in release.BUMPS], ["2.0.0", "1.3.0", "1.2.11"])

    def test_notes_cover_changes_since_the_last_release(self):
        self.git("tag", "v1.0.0")
        self.commit("Add dark mode\n\n- A button\n- A setting\n\nCo-Authored-By: A <a@example.com>")
        self.commit("Fix Resume [Patch] (#7)")
        text = release.notes(self.root, "1.0.1", "11.0", False)
        self.assertIn("### Fix Resume (#7)\n\n### Add dark mode\n\n- A button\n- A setting\n", text)
        self.assertNotIn("Add downloads", text)
        self.assertNotIn("example.com", text)
        self.assertIn("Download-Manager-1.0.1-arm64.dmg", text)
        self.assertIn("Download-Manager-1.0.1-setup.exe", text)
        self.assertIn("Download-Manager-1.0.1-portable.exe", text)
        self.assertIn("Download-Manager-1.0.1.deb", text)
        self.assertIn("Download-Manager-1.0.1-x86_64.AppImage", text)
        self.assertIn("Run anyway", text)
        self.assertIn("Open Anyway", text)
        self.assertNotIn("Open Anyway", release.notes(self.root, "1.0.1", "11.0", True))


if __name__ == "__main__":
    unittest.main()
