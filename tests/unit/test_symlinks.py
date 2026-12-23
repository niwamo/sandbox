import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from sandbox.manifest import Mount, SymlinkMountingMode  # noqa: E402
from sandbox.symlinks import find_symlink_mounts  # noqa: E402


class SymlinkMountsTest(unittest.TestCase):
    """Tests for ``find_symlink_mounts`` using real files and symlinks.

    Each test builds a small tree in a temp directory: ``dotclaude/`` is the host
    directory being mounted, and ``dotfiles/settings.json`` is a file outside it
    for links to point at. ``dotclaude/`` is mounted at ``/c`` in the container.
    """

    def setUp(self):
        # realpath so macOS's /tmp -> /private/tmp doesn't skew expected host paths
        self.tmp = Path(os.path.realpath(tempfile.mkdtemp()))
        self.src = self.tmp / "dotclaude"
        self.src.mkdir()
        self.dotfiles = self.tmp / "dotfiles"
        self.dotfiles.mkdir()
        (self.dotfiles / "settings.json").write_text("{}")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def _mounts(self, mode=SymlinkMountingMode.FILE):
        return find_symlink_mounts(
            Mount(str(self.src), "/c", symlink_mounting_mode=mode)
        )

    def test_absolute_link_is_mounted_at_its_target(self):
        target = self.dotfiles / "settings.json"
        (self.src / "settings.json").symlink_to(target)
        self.assertEqual(self._mounts(), [Mount(str(target), str(target))])

    def test_relative_link_resolves_from_the_container_side(self):
        (self.src / "settings.json").symlink_to("../dotfiles/settings.json")
        self.assertEqual(
            self._mounts(),
            [Mount(str(self.dotfiles / "settings.json"), "/dotfiles/settings.json")],
        )

    def test_dir_mode_mounts_the_parent_once(self):
        (self.dotfiles / "keybindings.json").write_text("{}")
        for name in ("settings.json", "keybindings.json"):
            (self.src / name).symlink_to(self.dotfiles / name)
        self.assertEqual(
            self._mounts(SymlinkMountingMode.DIR),
            [Mount(str(self.dotfiles), str(self.dotfiles))],
        )

    def test_working_broken_and_root_links_are_skipped(self):
        (self.src / "real.json").write_text("{}")
        (self.src / "alias.json").symlink_to("real.json")
        (self.src / "gone.json").symlink_to(self.tmp / "nope.json")
        (self.src / "root").symlink_to("/")
        self.assertEqual(self._mounts(), [])

    def test_nested_links_are_followed_and_cycles_end(self):
        other = self.tmp / "other"
        other.mkdir()
        (self.src / "dotfiles").symlink_to(self.dotfiles)
        (self.dotfiles / "other").symlink_to(other)
        (other / "back").symlink_to(self.src)
        self.assertEqual(
            self._mounts(),
            [Mount(str(p), str(p)) for p in (self.dotfiles, other, self.src)],
        )


if __name__ == "__main__":
    unittest.main()
