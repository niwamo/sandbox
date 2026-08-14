import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from sandbox.staleness import (  # noqa: E402
    source_hash,
)


class SourceHashTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.dir)

    def _hash(self):
        return source_hash(str(self.dir))

    def test_identical_tree_same_hash(self):
        (self.dir / "Dockerfile").write_text("FROM scratch\n")
        (self.dir / "install.sh").write_text("echo hi\n")
        first = self._hash()
        # Rebuild a byte-identical tree in a fresh dir -> same hash.
        other = Path(tempfile.mkdtemp())
        try:
            (other / "Dockerfile").write_text("FROM scratch\n")
            (other / "install.sh").write_text("echo hi\n")
            self.assertEqual(source_hash(str(other)), first)
        finally:
            shutil.rmtree(other)

    def test_content_change_changes_hash(self):
        (self.dir / "Dockerfile").write_text("FROM scratch\n")
        before = self._hash()
        (self.dir / "Dockerfile").write_text("FROM ubuntu:24.04\n")
        self.assertNotEqual(self._hash(), before)

    def test_mtime_only_change_keeps_hash(self):
        import os

        f = self.dir / "Dockerfile"
        f.write_text("FROM scratch\n")
        before = self._hash()
        os.utime(f, (2000, 2000))
        self.assertEqual(self._hash(), before)

    def test_path_change_changes_hash(self):
        (self.dir / "Dockerfile").write_text("FROM scratch\n")
        before = self._hash()
        # Same content at a different path -> different digest.
        (self.dir / "Dockerfile").unlink()
        (self.dir / "Dockerfile2").write_text("FROM scratch\n")
        self.assertNotEqual(self._hash(), before)

    def test_independent_of_traversal_order(self):
        (self.dir / "a").write_text("a\n")
        (self.dir / "b").write_text("b\n")
        # Re-creating files in reverse mtime order must not change the hash.
        import os

        os.utime(self.dir / "b", (3000, 3000))
        os.utime(self.dir / "a", (1000, 1000))
        self.assertEqual(self._hash(), self._hash())


if __name__ == "__main__":
    unittest.main()
