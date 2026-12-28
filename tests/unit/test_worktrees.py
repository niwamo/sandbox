import os
import shutil
import tempfile
import unittest
from pathlib import Path

from sandbox.manifest import Mount
from sandbox.worktrees import find_git_dir_mounts


class GitDirMountsTest(unittest.TestCase):
    """Tests for ``find_git_dir_mounts`` using hand-written ``.git`` pointer files."""

    def setUp(self):
        # realpath so macOS's /tmp -> /private/tmp doesn't skew expected host paths
        self.tmp = Path(os.path.realpath(tempfile.mkdtemp()))
        self.git_dir = self.tmp / "repo" / ".git"
        self.git_dir.mkdir(parents=True)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_absolute_pointer_mounts_the_shared_git_dir_at_its_host_path(self):
        private = self.git_dir / "worktrees" / "feature"
        private.mkdir(parents=True)
        (private / "commondir").write_text("../..\n")
        worktree = self.tmp / "feature"
        worktree.mkdir()
        (worktree / ".git").write_text(f"gitdir: {private}\n")
        self.assertEqual(
            find_git_dir_mounts(Mount(str(worktree), "/c")),
            [Mount(str(self.git_dir), str(self.git_dir))],
        )

    def test_relative_pointer_resolves_from_the_container_side(self):
        private = self.git_dir / "modules" / "sub"
        private.mkdir(parents=True)
        submodule = self.tmp / "repo" / "sub"
        submodule.mkdir()
        (submodule / ".git").write_text("gitdir: ../.git/modules/sub\n")
        self.assertEqual(
            find_git_dir_mounts(Mount(str(submodule), "/w/repo/sub")),
            [Mount(str(private), "/w/repo/.git/modules/sub")],
        )

    def test_regular_checkout_does_not_need_mounts(self):
        self.assertEqual(find_git_dir_mounts(Mount(str(self.tmp / "repo"), "/c")), [])


if __name__ == "__main__":
    unittest.main()
