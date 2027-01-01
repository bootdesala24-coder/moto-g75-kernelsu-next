"""Regression tests for fixed KernelSU fork ancestry."""
import contextlib
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_susfs import pin_ksu_upstream_base


class ForkBaseTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.repo = Path(self.temp.name)
        self.git("init", "-q")
        self.git("config", "user.name", "Build test")
        self.git("config", "user.email", "build-test@example.invalid")
        self.git("commit", "--allow-empty", "-qm", "base")
        self.base = self.git("rev-parse", "HEAD")
        self.git("commit", "--allow-empty", "-qm", "fork")
        self.fork = self.git("rev-parse", "HEAD")
        self.git("checkout", "--orphan", "other", "-q")
        self.git("commit", "--allow-empty", "-qm", "unrelated")
        self.unrelated = self.git("rev-parse", "HEAD")
        self.git("tag", "origin/dev", self.unrelated)
        self.git("update-ref", "refs/remotes/origin/dev", self.unrelated)
        self.git("checkout", "--detach", "-q", self.fork)

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.repo, check=True,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              text=True).stdout.strip()

    def test_qualified_ref_is_pinned_even_if_a_tag_has_same_short_name(self):
        with contextlib.redirect_stdout(io.StringIO()):
            pin_ksu_upstream_base(self.repo, self.base)
        self.assertEqual(self.git("rev-parse", "refs/remotes/origin/dev"), self.base)
        self.assertEqual(self.git("merge-base", "HEAD", "refs/remotes/origin/dev"),
                         self.base)
        self.assertEqual(self.git("rev-parse", "refs/tags/origin/dev"), self.unrelated)

    def test_non_ancestor_is_rejected_before_changing_the_ref(self):
        with contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(subprocess.CalledProcessError):
                pin_ksu_upstream_base(self.repo, self.unrelated)
        self.assertEqual(self.git("rev-parse", "refs/remotes/origin/dev"),
                         self.unrelated)


if __name__ == "__main__":
    unittest.main()
