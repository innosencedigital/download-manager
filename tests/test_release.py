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
        self.series("1.0")
        self.commit("Add downloads")

    def git(self, *args):
        subprocess.run(["git", "-C", self.root, "-c", "user.name=T", "-c", "user.email=t@example.com",
                        "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false"] + list(args), check=True)

    def commit(self, message):
        self.git("commit", "-q", "--allow-empty", "-m", message)

    def series(self, text):
        with open(os.path.join(self.root, "VERSION"), "w") as f:
            f.write(text + "\n")

    def test_numbers_go_up(self):
        self.assertEqual(release.next_version(self.root), "1.0.0")
        self.git("tag", "v1.0.0")
        self.assertEqual(release.next_version(self.root), "", "already released")
        self.git("tag", "v1.0.9")
        self.git("tag", "v1.0.10")
        self.git("tag", "vnext")
        self.commit("Fix it")
        self.assertEqual(release.next_version(self.root), "1.0.11")
        self.series("1.1")
        self.assertEqual(release.next_version(self.root), "1.1.0")

    def test_bad_version_file(self):
        self.series("one")
        self.assertRaises(SystemExit, release.next_version, self.root)
        self.git("tag", "v2.0.0")
        self.commit("More")
        self.series("1.9")
        self.assertRaises(SystemExit, release.next_version, self.root)

    def test_notes_cover_changes_since_the_last_release(self):
        self.git("tag", "v1.0.0")
        self.commit("Add dark mode\n\n- A button\n- A setting\n\nCo-Authored-By: A <a@example.com>")
        self.commit("Fix Resume")
        text = release.notes(self.root, "1.0.1", "11.0", False)
        self.assertIn("### Fix Resume\n\n### Add dark mode\n\n- A button\n- A setting\n", text)
        self.assertNotIn("Add downloads", text)
        self.assertNotIn("example.com", text)
        self.assertIn("Haul-1.0.1-arm64.dmg", text)
        self.assertIn("Open Anyway", text)
        self.assertNotIn("Open Anyway", release.notes(self.root, "1.0.1", "11.0", True))


if __name__ == "__main__":
    unittest.main()
