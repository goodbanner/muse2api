"""Exercise the local rebase helper in disposable Git repositories only."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "tools/sync_upstream.sh"


class LocalSyncTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="muse-sync-test-")
        self.addCleanup(self.temp.cleanup)
        self.repo = Path(self.temp.name)
        self.git("init", "-b", "main")
        self.git("config", "user.email", "fixture@localhost")
        self.git("config", "user.name", "Offline Fixture")
        (self.repo / "tools").mkdir()
        shutil.copyfile(SCRIPT, self.repo / "tools/sync_upstream.sh")
        (self.repo / "shared.txt").write_text("base\n")
        self.commit("base")
        self.base = self.git("rev-parse", "HEAD")
        self.git("branch", "local/base")

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.repo, stderr=subprocess.PIPE).decode().strip()

    def commit(self, message):
        self.git("add", "tools/sync_upstream.sh", "shared.txt")
        if (self.repo / "custom.txt").exists():
            self.git("add", "custom.txt")
        self.git("commit", "-m", message)

    def branches(self, conflict=False):
        (self.repo / "shared.txt").write_text("upstream\n")
        self.commit("upstream")
        self.target = self.git("rev-parse", "HEAD")
        self.git("update-ref", "refs/remotes/origin/main", self.target)
        self.git("checkout", "-b", "local/custom", self.base)
        (self.repo / ("shared.txt" if conflict else "custom.txt")).write_text("custom\n")
        self.commit("local patch")
        self.custom = self.git("rev-parse", "HEAD")

    def run_helper(self, mode):
        return subprocess.run(["bash", str(self.repo / "tools/sync_upstream.sh"), mode, self.target],
                              cwd=self.repo, text=True, capture_output=True, timeout=10)

    def test_check_does_not_mutate_refs(self):
        self.branches()
        before = self.git("show-ref")
        self.assertEqual(self.run_helper("--check").returncode, 0)
        self.assertEqual(before, self.git("show-ref"))

    def test_apply_preserves_patch_and_backup(self):
        self.branches()
        result = self.run_helper("--apply")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.git("rev-parse", "local/base"), self.target)
        tag = self.git("tag", "--list", "backup/*")
        self.assertTrue(tag)
        self.assertEqual(self.git("rev-parse", tag), self.custom)
        self.assertEqual((self.repo / "custom.txt").read_text(), "custom\n")
        self.assertEqual((self.repo / "shared.txt").read_text(), "upstream\n")
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_dirty_checkout_and_wrong_branch_refused(self):
        self.branches()
        (self.repo / "untracked.txt").write_text("keep me\n")
        self.assertNotEqual(self.run_helper("--apply").returncode, 0)
        self.assertEqual(self.git("rev-parse", "HEAD"), self.custom)
        self.git("checkout", "main")
        self.assertNotEqual(self.run_helper("--check").returncode, 0)
        self.assertEqual(self.git("tag", "--list"), "")

    def test_conflict_preserves_base_and_exact_abort_point(self):
        self.branches(conflict=True)
        result = self.run_helper("--apply")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.git("rev-parse", "local/base"), self.base)
        tag = self.git("tag", "--list", "backup/*")
        self.assertEqual(self.git("rev-parse", tag), self.custom)
        self.git("rebase", "--abort")
        self.assertEqual(self.git("rev-parse", "HEAD"), self.custom)


if __name__ == "__main__":
    unittest.main(verbosity=2)
