import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from sandbox.manifest import (  # noqa: E402
    discover_images,
    find_manifest_dir,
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
        image_dir = self._write_image("demo", {})
        manifest = load_manifest(image_dir, "demo")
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
        self.assertEqual(manifest.workdir_mount.container_path, "{cwd}")
        self.assertEqual(manifest.context_dir, str(self.root / "demo"))

    def test_fields_are_parsed(self):
        image_dir = self._write_image(
            "claude",
            {
                "user": "1000:1000",
                "mounts": [{"src": "~/.fakeclaude", "dst": "/home/ubuntu/.fakeclaude"}],
                "env_passthrough": ["FAKECLAUDE_CODE_OAUTH_TOKEN"],
                "command": ["bash"],
            },
        )
        manifest = load_manifest(image_dir, "claude")
        assert manifest is not None

        self.assertEqual(manifest.user, "1000:1000")
        self.assertEqual(len(manifest.mounts), 1)
        self.assertEqual(manifest.mounts[0].src, "~/.fakeclaude")
        self.assertEqual(manifest.mounts[0].dst, "/home/ubuntu/.fakeclaude")
        self.assertFalse(manifest.mounts[0].required)
        self.assertEqual(manifest.env_passthrough, ["FAKECLAUDE_CODE_OAUTH_TOKEN"])
        self.assertEqual(manifest.command, ["bash"])

    def test_symlink_mounting_mode_parsing(self):
        cases = [
            (None, None),
            (False, None),
            ("file", "file"),
            ("dir", "dir"),
        ]
        for i, (value, expected) in enumerate(cases):
            mount = {"src": "~/x", "dst": "/x"}
            if value is not None:
                mount["symlink_mounting_mode"] = value
            image_dir = self._write_image(f"img{i}", {"mounts": [mount]})
            manifest = load_manifest(image_dir, f"img{i}")
            assert manifest is not None
            self.assertEqual(manifest.mounts[0].symlink_mounting_mode, expected, value)

    def test_invalid_symlink_mounting_mode_raises(self):
        for i, value in enumerate(["all", True]):
            mount = {"src": "~/x", "dst": "/x", "symlink_mounting_mode": value}
            image_dir = self._write_image(f"bad{i}", {"mounts": [mount]})
            with self.assertRaises(ValueError):
                load_manifest(image_dir, f"bad{i}")

    def test_null_workdir_mount_disables_it(self):
        image_dir = self._write_image("nomount", {"workdir_mount": None})
        manifest = load_manifest(image_dir, "nomount")
        assert manifest is not None
        self.assertIsNone(manifest.workdir_mount)

    def test_image_without_manifest_uses_defaults(self):
        image_dir = self._write_image("bare")  # Dockerfile only, no manifest.json
        manifest = load_manifest(image_dir, "bare")
        assert manifest is not None
        self.assertEqual(manifest.name, "bare")
        self.assertEqual(manifest.tag, "niwamo/bare:latest")
        self.assertIsNone(manifest.user)
        self.assertEqual(manifest.mounts, [])

    def test_nonexistent_dir_returns_none(self):
        # Regression: load_manifest must not fabricate a manifest for a directory
        # that was never checked for a Dockerfile (or doesn't exist at all) --
        # callers like `sb .` rely on None to mean "not a real image".
        self.assertIsNone(load_manifest(self.root / "missing", "missing"))

    def test_dir_without_dockerfile_is_not_an_image(self):
        # A manifest.json without a Dockerfile does not make a directory an image.
        no_dockerfile = self.root / "no_dockerfile"
        no_dockerfile.mkdir()
        (no_dockerfile / "manifest.json").write_text("{}")
        self.assertIsNone(load_manifest(no_dockerfile, "no_dockerfile"))

    def test_discover_lists_dirs_with_a_dockerfile(self):
        self._write_image("a", {})
        self._write_image("b")  # no manifest, still an image
        (self.root / "not_an_image").mkdir()
        self.assertEqual(discover_images([self.root]), ["a", "b"])


class FindManifestDirTest(unittest.TestCase):
    """find_manifest_dir/discover_images search every root, not just the first."""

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
        found = find_manifest_dir([self.first, self.second], "only-second")
        self.assertEqual(found, self.second / "only-second")

    def test_earlier_root_wins_on_conflict(self):
        self._write_image(self.first, "dup", {"tag": "from-first"})
        self._write_image(self.second, "dup", {"tag": "from-second"})
        found = find_manifest_dir([self.first, self.second], "dup")
        self.assertEqual(found, self.first / "dup")

    def test_returns_none_when_no_root_has_it(self):
        self.assertIsNone(find_manifest_dir([self.first, self.second], "nope"))

    def test_discover_unions_and_dedupes_across_roots(self):
        self._write_image(self.first, "a")
        self._write_image(self.first, "shared")
        self._write_image(self.second, "shared")
        self._write_image(self.second, "b")
        self.assertEqual(
            discover_images([self.first, self.second]), ["a", "b", "shared"]
        )


class LocalManifestTest(unittest.TestCase):
    """`.sandbox/` defines an image keyed by the project dir's basename."""

    def setUp(self):
        self.project = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.project)

    def _write_local(self, manifest=None):
        local_dir = self.project / ".sandbox"
        local_dir.mkdir()
        (local_dir / "Dockerfile").write_text("FROM ubuntu:24.04\n")
        if manifest is not None:
            (local_dir / "manifest.json").write_text(json.dumps(manifest))
        return local_dir

    def test_missing_sandbox_dir_returns_none(self):
        self.assertIsNone(load_manifest(self.project / ".sandbox", "myproject"))

    def test_dockerfile_is_required(self):
        local_dir = self.project / ".sandbox"
        local_dir.mkdir()
        (local_dir / "manifest.json").write_text("{}")
        self.assertIsNone(load_manifest(local_dir, "myproject"))

    def test_dockerfile_alone_uses_defaults(self):
        local_dir = self._write_local()  # no manifest.json
        manifest = load_manifest(local_dir, "myproject")
        assert manifest is not None
        self.assertEqual(manifest.name, "myproject")
        self.assertEqual(manifest.tag, "niwamo/myproject:latest")

    def test_manifest_name_overrides_the_default(self):
        local_dir = self._write_local({"name": "custom"})
        manifest = load_manifest(local_dir, "myproject")
        assert manifest is not None
        self.assertEqual(manifest.name, "custom")

    def test_context_defaults_inside_the_sandbox_dir(self):
        local_dir = self._write_local()
        manifest = load_manifest(local_dir, "myproject")
        assert manifest is not None
        self.assertEqual(manifest.context_dir, str(local_dir.resolve()))


class ResolveImageRootsTest(unittest.TestCase):
    def setUp(self):
        self.saved_env = os.environ.get("SANDBOX_IMAGES_DIR")
        self.saved_cwd = os.getcwd()
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        os.chdir(self.saved_cwd)
        if self.saved_env is None:
            os.environ.pop("SANDBOX_IMAGES_DIR", None)
        else:
            os.environ["SANDBOX_IMAGES_DIR"] = self.saved_env
        shutil.rmtree(self.tmp)

    def test_env_override_is_first(self):
        os.environ["SANDBOX_IMAGES_DIR"] = str(self.tmp)
        self.assertEqual(resolve_image_roots()[0], self.tmp)

    def test_nonexistent_roots_are_omitted(self):
        os.environ["SANDBOX_IMAGES_DIR"] = str(self.tmp / "does-not-exist")
        self.assertNotIn(self.tmp / "does-not-exist", resolve_image_roots())

    def test_finds_repo_images_in_editable_install(self):
        # an editable/source-tree install (`pip install -e .`) finds nothing via the
        # packaged-copy lookup. resolve_image_roots must still locate images/ via
        # _nearby_images_root.
        os.chdir(self.tmp)
        missing_packaged = self.tmp / "not-a-real-package"
        with patch("importlib.resources.files", return_value=missing_packaged):
            roots = resolve_image_roots()
        repo_images = Path(__file__).resolve().parents[2] / "images"
        self.assertIn(repo_images, roots)

    def test_local_sandbox_registry_precedes_cwd_images(self):
        # .sandbox/ with no top-level Dockerfile is a registry root, and local roots
        # outrank the packaged defaults.
        os.chdir(self.tmp)
        (self.tmp / ".sandbox" / "dummy").mkdir(parents=True)
        (self.tmp / ".sandbox" / "dummy" / "Dockerfile").write_text("FROM x\n")
        (self.tmp / "images").mkdir()
        roots = resolve_image_roots()
        self.assertEqual(roots[:2], [self.tmp / ".sandbox", self.tmp / "images"])

    def test_local_sandbox_single_image_is_excluded_from_roots(self):
        # A .sandbox/Dockerfile makes it the local image (reachable only via `sb .`),
        # not a registry root -- the two modes are mutually exclusive.
        os.chdir(self.tmp)
        (self.tmp / ".sandbox").mkdir()
        (self.tmp / ".sandbox" / "Dockerfile").write_text("FROM x\n")
        self.assertNotIn(self.tmp / ".sandbox", resolve_image_roots())


class RealManifestsTest(unittest.TestCase):
    """The manifests shipped in the repo load and carry the expected config."""

    def setUp(self):
        self.root = Path(__file__).resolve().parents[2] / "images"

    def test_claude(self):
        manifest = load_manifest(self.root / "claude", "claude")
        assert manifest is not None
        # claude relies on the default remap_user; it sets no explicit user.
        self.assertIsNone(manifest.user)
        self.assertTrue(manifest.remap_user)
        dsts = {m.dst for m in manifest.mounts}
        self.assertIn("/home/ubuntu/.claude", dsts)
        self.assertIn("CLAUDE_CODE_OAUTH_TOKEN", manifest.env_passthrough)

    def test_gemini(self):
        manifest = load_manifest(self.root / "gemini", "gemini")
        assert manifest is not None
        self.assertIsNone(manifest.user)
        self.assertEqual(manifest.env_passthrough, ["GEMINI_API_KEY"])


if __name__ == "__main__":
    unittest.main()
