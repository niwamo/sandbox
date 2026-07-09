import os
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from sandbox.staleness import (  # noqa: E402
    is_stale,
    newest_source_mtime,
    parse_docker_time,
)


class ParseDockerTimeTest(unittest.TestCase):
    def test_nanoseconds_and_z(self):
        # 1970-01-01T00:00:01.5Z is one and a half seconds past the epoch (UTC).
        self.assertAlmostEqual(parse_docker_time("1970-01-01T00:00:01.500000000Z"), 1.5)

    def test_plain_z(self):
        self.assertAlmostEqual(parse_docker_time("1970-01-01T00:00:10Z"), 10.0)

    def test_explicit_offset(self):
        # 01:00:00 at +01:00 is the epoch.
        self.assertAlmostEqual(parse_docker_time("1970-01-01T01:00:00+01:00"), 0.0)


class SourceMtimeTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.dir)

    def test_newest_file_wins(self):
        # newest_source_mtime walks files and directories, so set every mtime
        # explicitly (deepest first, since writing a child updates its parent).
        old = self.dir / "old.txt"
        sub = self.dir / "sub"
        new = sub / "new.txt"
        sub.mkdir()
        old.write_text("a")
        new.write_text("b")
        os.utime(new, (2000, 2000))
        os.utime(old, (1000, 1000))
        os.utime(sub, (1500, 1500))
        os.utime(self.dir, (1000, 1000))
        self.assertEqual(newest_source_mtime(str(self.dir)), 2000.0)

    def test_is_stale_true_when_source_newer(self):
        f = self.dir / "Dockerfile"
        f.write_text("FROM scratch")
        os.utime(f, (5000, 5000))
        self.assertTrue(is_stale(4000.0, str(self.dir)))

    def test_is_stale_false_when_image_newer(self):
        f = self.dir / "Dockerfile"
        f.write_text("FROM scratch")
        os.utime(f, (5000, 5000))
        self.assertFalse(is_stale(time.time() + 10_000, str(self.dir)))


if __name__ == "__main__":
    unittest.main()
