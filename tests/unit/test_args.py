import io
import shutil
import tempfile
import unittest
from pathlib import Path
from typing import Any

from fakes import FakeDocker
from sandbox.manifest import (
    Manifest,
    Mount,
    SymlinkMountingMode,
    WorkdirMount,
)
from sandbox.run import (
    Context,
    Options,
    assemble_env,
    assemble_run_args,
    launch,
    parse_mount_spec,
    safe_basename,
)
from sandbox.staleness import LABEL_KEY, source_hash


def make_manifest(**overrides):
    base: dict[str, Any] = dict(
        name="demo",
        context_dir="/ctx",
        dockerfile="Dockerfile",
        tag="niwamo/demo:latest",
        user=None,
        remap_user=True,
        mounts=[],
        env_passthrough=[],
        workdir_mount=WorkdirMount(),
        command=None,
        interactive=True,
    )
    base.update(overrides)
    return Manifest(**base)


class SafeBasenameTest(unittest.TestCase):
    def test_normal_name(self):
        self.assertEqual(safe_basename("/home/me/myproj"), "myproj")

    def test_root_falls_back(self):
        self.assertEqual(safe_basename("/"), "workspace")

    def test_unsafe_chars_fall_back(self):
        self.assertEqual(safe_basename("/home/me/my proj"), "workspace")


class ParseMountSpecTest(unittest.TestCase):
    def test_basic(self):
        self.assertEqual(parse_mount_spec("/a:/b"), Mount("/a", "/b", required=True))

    def test_readonly(self):
        self.assertEqual(
            parse_mount_spec("/a:/b:ro"), Mount("/a", "/b", ro=True, required=True)
        )

    def test_windows_source(self):
        self.assertEqual(
            parse_mount_spec(r"C:\x:/y"), Mount(r"C:\x", "/y", required=True)
        )

    def test_missing_separator_raises(self):
        with self.assertRaises(ValueError):
            parse_mount_spec("/justone")


class AssembleEnvTest(unittest.TestCase):
    def test_passthrough_forwarded_by_name_without_override(self):
        manifest = make_manifest(env_passthrough=["TOK", "UNSET"])
        opts = Options()
        # TOK is set on the host (forwarded by name); UNSET is dropped. No value is
        # injected because the host value is inherited.
        self.assertEqual(assemble_env(manifest, opts, {"TOK": "v"}), (["TOK"], {}))

    def test_explicit_value_becomes_an_override(self):
        manifest = make_manifest(env_passthrough=["TOK"])
        opts = Options(env=["TOK=override"])
        self.assertEqual(
            assemble_env(manifest, opts, {"TOK": "host"}),
            (["TOK"], {"TOK": "override"}),
        )

    def test_all_env_applies_denylist(self):
        manifest = make_manifest()
        opts = Options(all_env=True)
        env = {"PATH": "/bin", "HOME": "/h", "HOSTNAME": "x", "FOO": "bar"}
        self.assertEqual(assemble_env(manifest, opts, env), (["FOO"], {}))

    def test_bare_env_dropped_when_unset(self):
        manifest = make_manifest()
        opts = Options(env=["NOPE"])
        self.assertEqual(assemble_env(manifest, opts, {}), ([], {}))


class AssembleRunArgsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.cwd = self.tmp / "myproj"
        self.cwd.mkdir()
        self.home = self.tmp / "home"
        (self.home / ".fakeclaude").mkdir(parents=True)
        (self.home / ".fakeclaude.json").write_text("{}")
        self.env = {"HOME": str(self.home)}

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def _ctx(self, is_tty=False, **env):
        merged = dict(self.env)
        merged.update(env)
        return Context(cwd=str(self.cwd), env=merged, is_tty=is_tty, windows=False)

    def test_claude_golden(self):
        manifest = make_manifest(
            name="fakeclaude",
            tag="niwamo/fakeclaude:latest",
            user="1000:1000",
            mounts=[
                Mount("~/.fakeclaude", "/home/ubuntu/.fakeclaude"),
                Mount("~/.fakeclaude.json", "/home/ubuntu/.fakeclaude.json"),
            ],
            env_passthrough=["FAKECLAUDE_CODE_OAUTH_TOKEN"],
        )
        args, env = assemble_run_args(
            manifest, Options(), self._ctx(FAKECLAUDE_CODE_OAUTH_TOKEN="tok")
        )
        self.assertEqual(
            args,
            [
                "run",
                "--rm",
                "-u",
                "1000:1000",
                "--mount",
                f"type=bind,source={self.cwd},target={self.cwd}",
                "--mount",
                f"type=bind,source={self.home}/.fakeclaude,"
                "target=/home/ubuntu/.fakeclaude",
                "--mount",
                f"type=bind,source={self.home}/.fakeclaude.json,"
                "target=/home/ubuntu/.fakeclaude.json",
                "-e",
                "FAKECLAUDE_CODE_OAUTH_TOKEN",
                "-w",
                str(self.cwd),
                "niwamo/fakeclaude:latest",
            ],
        )
        # Passthrough vars are forwarded by name and inherited from the environment,
        # so no value is injected and the secret never reaches the command line.
        self.assertEqual(env, {})
        self.assertNotIn("tok", " ".join(args))

    def test_gemini_golden_root_user(self):
        manifest = make_manifest(
            name="gemini",
            tag="niwamo/gemini:latest",
            env_passthrough=["GEMINI_API_KEY"],
        )
        args, env = assemble_run_args(
            manifest, Options(), self._ctx(GEMINI_API_KEY="k")
        )
        self.assertEqual(
            args,
            [
                "run",
                "--rm",
                "--mount",
                f"type=bind,source={self.cwd},target={self.cwd}",
                "-e",
                "GEMINI_API_KEY",
                "-w",
                str(self.cwd),
                "niwamo/gemini:latest",
            ],
        )
        self.assertEqual(env, {})

    def test_explicit_env_value_not_on_command_line(self):
        opts = Options(env=["SECRET=hunter2"])
        args, env = assemble_run_args(make_manifest(), opts, self._ctx())
        self.assertIn("-e", args)
        self.assertEqual(args[args.index("-e") + 1], "SECRET")
        self.assertEqual(env, {"SECRET": "hunter2"})
        self.assertNotIn("hunter2", " ".join(args))

    def test_tty_adds_it(self):
        args, _ = assemble_run_args(make_manifest(), Options(), self._ctx(is_tty=True))
        self.assertIn("-it", args)

    def test_user_override_and_name_and_command(self):
        manifest = make_manifest(user="1000:1000", command=["default"])
        opts = Options(user="0:0", name="c1", command=["bash", "-lc", "echo hi"])
        args, _ = assemble_run_args(manifest, opts, self._ctx())
        self.assertIn("--name", args)
        self.assertEqual(args[args.index("-u") + 1], "0:0")
        self.assertEqual(args[-3:], ["bash", "-lc", "echo hi"])

    def test_optional_missing_mount_is_skipped(self):
        manifest = make_manifest(
            mounts=[Mount("~/.does-not-exist", "/x", required=False)]
        )
        args, _ = assemble_run_args(manifest, Options(), self._ctx())
        self.assertNotIn("/x", " ".join(args))

    def test_required_missing_mount_raises(self):
        manifest = make_manifest(
            mounts=[Mount("~/.does-not-exist", "/x", required=True)]
        )
        with self.assertRaises(ValueError):
            assemble_run_args(manifest, Options(), self._ctx())

    def test_extra_cli_mount(self):
        src = self.tmp / "data"
        src.mkdir()
        opts = Options(mounts=[f"{src}:/data:ro"])
        args, _ = assemble_run_args(make_manifest(), opts, self._ctx())
        self.assertIn(f"type=bind,source={src},target=/data,readonly", args)

    def test_symlink_mounting_mode_adds_target_mounts(self):
        target = self.tmp / "dotfiles" / "settings.json"
        target.parent.mkdir()
        target.write_text("{}")
        (self.home / ".fakeclaude" / "settings.json").symlink_to(target)
        manifest = make_manifest(
            mounts=[
                Mount("~/.fakeclaude", "/home/ubuntu/.fakeclaude", ro=True),
                Mount("~/.fakeclaude", "/nofollow"),  # not opted in: adds nothing
            ]
        )
        manifest.mounts[0].symlink_mounting_mode = SymlinkMountingMode.FILE
        args, _ = assemble_run_args(manifest, Options(), self._ctx())
        self.assertIn(f"type=bind,source={target},target={target},readonly", args)
        self.assertEqual(" ".join(args).count(str(target)), 2)  # host and dst, once

    def test_symlink_mounting_mode_ignored_on_windows(self):
        target = self.tmp / "settings.json"
        target.write_text("{}")
        (self.home / ".fakeclaude" / "settings.json").symlink_to(target)
        mount = Mount(
            "~/.fakeclaude", "/c", symlink_mounting_mode=SymlinkMountingMode.FILE
        )
        ctx = self._ctx()
        ctx.windows = True
        args, _ = assemble_run_args(make_manifest(mounts=[mount]), Options(), ctx)
        self.assertNotIn(str(target), " ".join(args))

    def test_workdir_on_windows_is_mounted_under_opt(self):
        ctx = self._ctx()
        ctx.windows = True
        args, _ = assemble_run_args(make_manifest(), Options(), ctx)
        self.assertIn(f"type=bind,source={self.cwd},target=/opt/myproj", args)

    def test_worktree_git_dir_is_mounted(self):
        git_dir = self.tmp / "repo" / ".git"
        (git_dir / "worktrees" / "myproj").mkdir(parents=True)
        (git_dir / "worktrees" / "myproj" / "commondir").write_text("../..\n")
        (self.cwd / ".git").write_text(f"gitdir: {git_dir}/worktrees/myproj\n")
        args, _ = assemble_run_args(make_manifest(), Options(), self._ctx())
        self.assertIn(f"type=bind,source={git_dir},target={git_dir}", args)

    def test_null_workdir_mount_omits_workdir(self):
        manifest = make_manifest(workdir_mount=None)
        args, _ = assemble_run_args(manifest, Options(), self._ctx())
        self.assertNotIn("-w", args)
        self.assertNotIn("--mount", args)


class LaunchTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.cwd = self.tmp / "proj"
        self.cwd.mkdir()
        self.manifest = make_manifest(context_dir=str(self.tmp))
        # A Dockerfile marks the temp dir as a real build context so source_hash
        # has something to fingerprint; the hash that means "up to date".
        (self.tmp / "Dockerfile").write_text("FROM scratch\n")
        self.fresh = source_hash(str(self.tmp))

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def _ctx(self, **env):
        return Context(cwd=str(self.cwd), env=env, is_tty=False, windows=False)

    def test_explicit_env_value_reaches_exec_run_not_argv(self):
        docker = FakeDocker(label=self.fresh)
        launch(self.manifest, Options(env=["TOK=secret"]), self._ctx(), docker)
        run_call = [c for c in docker.calls if c[0] == "run"][0]
        run_args, run_env = run_call[1], run_call[2]
        self.assertEqual(run_env, {"TOK": "secret"})
        self.assertIn("TOK", run_args)
        self.assertNotIn("secret", " ".join(run_args))

    def test_passthrough_forwarded_by_name_without_injection(self):
        manifest = make_manifest(context_dir=str(self.tmp), env_passthrough=["TOK"])
        docker = FakeDocker(label=self.fresh)
        launch(manifest, Options(), self._ctx(TOK="secret"), docker)
        run_call = [c for c in docker.calls if c[0] == "run"][0]
        run_args, run_env = run_call[1], run_call[2]
        self.assertIn("TOK", run_args)
        # Inherited from the environment, not injected as an override.
        self.assertEqual(run_env, {})

    def test_dry_run_prints_and_does_not_touch_docker(self):
        docker = FakeDocker()
        out = io.StringIO()
        code = launch(
            self.manifest, Options(dry_run=True), self._ctx(), docker, out=out
        )
        self.assertEqual(code, 0)
        self.assertTrue(out.getvalue().startswith("docker run --rm"))
        self.assertEqual(docker.calls, [])

    def test_mounts_are_printed_to_stderr(self):
        manifest = make_manifest(context_dir=str(self.tmp))
        err = io.StringIO()
        launch(manifest, Options(dry_run=True), self._ctx(), FakeDocker(), err=err)
        err_text = err.getvalue()
        assert all([word in err_text for word in ("mount", str(self.cwd))])

    def test_missing_image_builds_then_runs(self):
        docker = FakeDocker(exists=False)
        code = launch(self.manifest, Options(), self._ctx(), docker)
        self.assertEqual(code, 0)
        kinds = [call[0] for call in docker.calls]
        self.assertEqual(kinds, ["inspect", "build", "run"])

    def test_no_build_with_missing_image_errors(self):
        docker = FakeDocker(exists=False)
        err = io.StringIO()
        code = launch(
            self.manifest, Options(no_build=True), self._ctx(), docker, err=err
        )
        self.assertEqual(code, 1)
        self.assertIn("missing", err.getvalue())
        self.assertNotIn("build", [call[0] for call in docker.calls])

    def test_fresh_image_skips_build(self):
        # The image's stamped source hash matches the current context hash.
        docker = FakeDocker(label=self.fresh)
        code = launch(self.manifest, Options(), self._ctx(), docker)
        self.assertEqual(code, 0)
        self.assertEqual([call[0] for call in docker.calls], ["inspect", "run"])

    def test_stale_label_rebuilds(self):
        # The stamped hash is present but wrong (source changed) -> rebuild.
        docker = FakeDocker(label="out-of-date-hash")
        code = launch(self.manifest, Options(), self._ctx(), docker)
        self.assertEqual(code, 0)
        kinds = [call[0] for call in docker.calls]
        self.assertEqual(kinds, ["inspect", "build", "run"])
        # The new source hash is stamped on the rebuild.
        build_call = [c for c in docker.calls if c[0] == "build"][0]
        labels = build_call[5]
        self.assertEqual(labels, {LABEL_KEY: self.fresh})

    def test_unlabeled_image_rebuilds(self):
        # Image built by an older sb (no label) -> rebuild to stamp one.
        docker = FakeDocker(label="")
        code = launch(self.manifest, Options(), self._ctx(), docker)
        self.assertEqual(code, 0)
        self.assertIn("build", [call[0] for call in docker.calls])

    def test_rebuild_forces_build(self):
        docker = FakeDocker(label=self.fresh)
        code = launch(self.manifest, Options(rebuild=True), self._ctx(), docker)
        self.assertEqual(code, 0)
        self.assertIn("build", [call[0] for call in docker.calls])

    def test_build_failure_returns_code(self):
        docker = FakeDocker(exists=False, build_code=7)
        err = io.StringIO()
        code = launch(self.manifest, Options(), self._ctx(), docker, err=err)
        self.assertEqual(code, 7)
        self.assertNotIn("run", [call[0] for call in docker.calls])


if __name__ == "__main__":
    unittest.main()
