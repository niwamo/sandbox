import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from sandbox.manifest import (  # noqa: E402
    discover_images,
    load_manifest,
    resolve_image_roots,
)


class ManifestLoadingTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.root)

    def _write_image(self, name, manifest=None, root=None):
        image_dir = (root or self.root) / name
        image_dir.mkdir()
        (image_dir / "Dockerfile").write_text("FROM ubuntu:24.04\n")
        if manifest is not None:
            (image_dir / "manifest.json").write_text(json.dumps(manifest))
        return image_dir

    def test_defaults_are_applied(self):
        self._write_image("demo", {})
        manifest = load_manifest([self.root], "demo")
        assert manifest is not None

        self.assertEqual(manifest.name, "demo")
        self.assertEqual(manifest.tag, "niwamo/demo:latest")
        self.assertEqual(manifest.dockerfile, "Dockerfile")
        self.assertIsNone(manifest.user)
        self.assertEqual(manifest.mounts, [])
        self.assertEqual(manifest.env_passthrough, [])
        self.assertIsNone(manifest.command)
        self.assertTrue(manifest.interactive)
        assert manifest.workdir_mount is not None
        self.assertTrue(manifest.workdir_mount.enabled)
        self.assertEqual(manifest.workdir_mount.container_path, "/opt/{basename}")
        self.assertEqual(manifest.context_dir, str(self.root / "demo"))

    def test_fields_are_parsed(self):
        self._write_image(
            "claude",
            {
                "user": "1000:1000",
                "mounts": [{"src": "~/.fakeclaude", "dst": "/home/ubuntu/.fakeclaude"}],
                "env_passthrough": ["FAKECLAUDE_CODE_OAUTH_TOKEN"],
                "command": ["bash"],
            },
        )
        manifest = load_manifest([self.root], "claude")
        assert manifest is not None

        self.assertEqual(manifest.user, "1000:1000")
        self.assertEqual(len(manifest.mounts), 1)
        self.assertEqual(manifest.mounts[0].src, "~/.fakeclaude")
        self.assertEqual(manifest.mounts[0].dst, "/home/ubuntu/.fakeclaude")
        self.assertFalse(manifest.mounts[0].required)
        self.assertEqual(manifest.env_passthrough, ["FAKECLAUDE_CODE_OAUTH_TOKEN"])
        self.assertEqual(manifest.command, ["bash"])

    def test_null_workdir_mount_disables_it(self):
        self._write_image("nomount", {"workdir_mount": None})
        manifest = load_manifest([self.root], "nomount")
        assert manifest is not None
        self.assertIsNone(manifest.workdir_mount)

    def test_image_without_manifest_uses_defaults(self):
        self._write_image("bare")  # Dockerfile only, no manifest.json
        manifest = load_manifest([self.root], "bare")
        assert manifest is not None
        self.assertEqual(manifest.name, "bare")
        self.assertEqual(manifest.tag, "niwamo/bare:latest")
        self.assertIsNone(manifest.user)
        self.assertEqual(manifest.mounts, [])

    def test_unknown_image_returns_none(self):
        self.assertIsNone(load_manifest([self.root], "missing"))

    def test_dir_without_dockerfile_is_not_an_image(self):
        # A manifest.json without a Dockerfile does not make a directory an image.
        no_dockerfile = self.root / "no_dockerfile"
        no_dockerfile.mkdir()
        (no_dockerfile / "manifest.json").write_text("{}")
        self.assertIsNone(load_manifest([self.root], "no_dockerfile"))

    def test_discover_lists_dirs_with_a_dockerfile(self):
        self._write_image("a", {})
        self._write_image("b")  # no manifest, still an image
        (self.root / "not_an_image").mkdir()
        self.assertEqual(discover_images([self.root]), ["a", "b"])


class MultiRootSearchTest(unittest.TestCase):
    """load_manifest/discover_images search every root, not just the first."""

    def setUp(self):
        self.first = Path(tempfile.mkdtemp())
        self.second = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.first)
        shutil.rmtree(self.second)

    def _write_image(self, root, name, manifest=None):
        image_dir = root / name
        image_dir.mkdir()
        (image_dir / "Dockerfile").write_text("FROM ubuntu:24.04\n")
        if manifest is not None:
            (image_dir / "manifest.json").write_text(json.dumps(manifest))
        return image_dir

    def test_falls_through_to_a_later_root(self):
        # "only-second" doesn't exist in the first (higher-precedence) root, so the
        # search should continue on to the second root instead of giving up.
        self._write_image(self.second, "only-second")
        manifest = load_manifest([self.first, self.second], "only-second")
        assert manifest is not None
        self.assertEqual(manifest.name, "only-second")

    def test_earlier_root_wins_on_conflict(self):
        self._write_image(self.first, "dup", {"tag": "from-first"})
        self._write_image(self.second, "dup", {"tag": "from-second"})
        manifest = load_manifest([self.first, self.second], "dup")
        assert manifest is not None
        self.assertEqual(manifest.tag, "from-first")

    def test_discover_unions_and_dedupes_across_roots(self):
        self._write_image(self.first, "a")
        self._write_image(self.first, "shared")
        self._write_image(self.second, "shared")
        self._write_image(self.second, "b")
        self.assertEqual(
            discover_images([self.first, self.second]), ["a", "b", "shared"]
        )


class ResolveImageRootsTest(unittest.TestCase):
    def setUp(self):
        self.saved = os.environ.get("SANDBOX_IMAGES_DIR")
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        if self.saved is None:
            os.environ.pop("SANDBOX_IMAGES_DIR", None)
        else:
            os.environ["SANDBOX_IMAGES_DIR"] = self.saved
        shutil.rmtree(self.tmp)

    def test_env_override_is_first(self):
        os.environ["SANDBOX_IMAGES_DIR"] = str(self.tmp)
        self.assertEqual(resolve_image_roots()[0], self.tmp)

    def test_nonexistent_roots_are_omitted(self):
        os.environ["SANDBOX_IMAGES_DIR"] = str(self.tmp / "does-not-exist")
        self.assertNotIn(self.tmp / "does-not-exist", resolve_image_roots())


class RealManifestsTest(unittest.TestCase):
    """The manifests shipped in the repo load and carry the expected config."""

    def setUp(self):
        self.root = Path(__file__).resolve().parents[1] / "images"

    def test_claude(self):
        manifest = load_manifest([self.root], "claude")
        assert manifest is not None
        # claude relies on the default remap_user; it sets no explicit user.
        self.assertIsNone(manifest.user)
        self.assertTrue(manifest.remap_user)
        dsts = {m.dst for m in manifest.mounts}
        self.assertIn("/home/ubuntu/.claude", dsts)
        self.assertIn("CLAUDE_CODE_OAUTH_TOKEN", manifest.env_passthrough)

    def test_gemini(self):
        manifest = load_manifest([self.root], "gemini")
        assert manifest is not None
        self.assertIsNone(manifest.user)
        self.assertEqual(manifest.env_passthrough, ["GEMINI_API_KEY"])


if __name__ == "__main__":
    unittest.main()
