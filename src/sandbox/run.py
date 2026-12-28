"""Orchestration: assemble the docker command from a manifest plus CLI options, then
build (if stale) and run.

``assemble_run_args`` is a pure function of explicit inputs (manifest, options, and a
Context carrying cwd/env/tty/os) so it can be tested directly without touching the
real environment or a docker daemon.
"""

import shlex
import sys
from dataclasses import dataclass, field, replace
from pathlib import Path

from sandbox.docker import DockerClient
from sandbox.manifest import Manifest, Mount
from sandbox.staleness import LABEL_KEY, source_hash
from sandbox.symlinks import find_symlink_mounts
from sandbox.worktrees import find_git_dir_mounts

# Forwarding these via --all-env would clobber the container's own values.
ALL_ENV_DENYLIST = {"PATH", "HOME", "HOSTNAME"}

# Characters allowed in a cwd basename used as a container mount path component.
_SAFE_BASENAME_CHARS = set(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-"
)
_FALLBACK_BASENAME = "workspace"


@dataclass
class Options:
    rebuild: bool = False
    no_build: bool = False
    env: list[str] = field(default_factory=list)
    all_env: bool = False
    mounts: list[str] = field(default_factory=list)
    user: str | None = None
    name: str | None = None
    dry_run: bool = False
    command: list[str] = field(default_factory=list)


@dataclass
class Context:
    cwd: str
    env: dict
    is_tty: bool
    windows: bool
    host_uid: int | None = None
    host_gid: int | None = None


def safe_basename(cwd: str) -> str:
    """Basename of cwd, sanitized for use as a container path component.

    The shell launcher mounted to ``/<basename>``, which breaks at the filesystem
    root or with odd names. We fall back to a fixed name in those cases.
    """
    base = Path(cwd).name
    if not base or base in (".", ".."):
        return _FALLBACK_BASENAME
    if all(char in _SAFE_BASENAME_CHARS for char in base):
        return base
    return _FALLBACK_BASENAME


def expand_path(value: str, ctx: Context) -> str:
    """Expand ``{cwd}``, ``{basename}``, leading ``~``, and ``${VAR}`` in a path.

    Missing vars become empty.
    """
    text = value.replace("{cwd}", ctx.cwd).replace("{basename}", safe_basename(ctx.cwd))
    if text.startswith("~"):
        home = ctx.env.get("HOME") or ctx.env.get("USERPROFILE") or ""
        text = home + text[1:]

    out = []
    i = 0
    while i < len(text):
        if text[i : i + 2] == "${":
            end = text.find("}", i + 2)
            if end == -1:
                out.append(text[i:])
                break
            out.append(ctx.env.get(text[i + 2 : end], ""))
            i = end + 1
        else:
            out.append(text[i])
            i += 1
    return "".join(out)


def parse_mount_spec(spec: str) -> Mount:
    """Parse ``SRC:DST[:ro|:rw]`` into a required mount.

    Splits from the right so a Windows ``C:\\path`` source is not mistaken for the
    SRC:DST separator.
    """
    ro = False
    body = spec
    for suffix in (":ro", ":rw"):
        if body.endswith(suffix):
            ro = suffix == ":ro"
            body = body[: -len(suffix)]
            break
    sep = body.rfind(":")
    if sep <= 0:
        raise ValueError(f"invalid mount spec (need SRC:DST): {spec!r}")
    return Mount(src=body[:sep], dst=body[sep + 1 :], ro=ro, required=True)


def assemble_env(
    manifest: Manifest, opts: Options, env: dict
) -> tuple[list[str], dict[str, str]]:
    """Decide which env vars to forward, and which values must be injected.

    Returns ``(names, overrides)``:

    - ``names`` is the ordered list of variable names to forward as ``-e KEY``.
    - ``overrides`` maps only the names whose value must be injected into docker's
      environment: the explicit ``--env KEY=VALUE`` literals. Passthrough and
      ``--all-env`` entries already exist in the host environment that docker
      inherits, so they are forwarded by name alone and carry no value here.

    Precedence (low to high): manifest passthrough, then ``--all-env``, then explicit
    ``--env``. Passthrough/bare-KEY entries are dropped when unset on the host, matching
    the shell launcher's ``${VAR:+...}`` behavior. Keeping literal values out of the
    docker arguments (and injecting them only through the environment) keeps secrets
    out of the process listing.
    """
    names: dict[str, None] = {}  # insertion-ordered set of names to forward
    overrides: dict[str, str] = {}

    for key in manifest.env_passthrough:
        if key in env:
            names[key] = None

    if opts.all_env:
        for key in env:
            if key not in ALL_ENV_DENYLIST:
                names[key] = None

    for item in opts.env:
        if "=" in item:
            key, value = item.split("=", 1)
            names[key] = None
            overrides[key] = value
        elif item in env:
            names[item] = None

    return list(names), overrides


def assemble_run_args(
    manifest: Manifest, opts: Options, ctx: Context
) -> tuple[list[str], dict[str, str]]:
    """Build the docker argument list and the env overrides to pass alongside it.

    Returns ``(args, env)``. ``args`` starts with ``run`` and references env vars by
    name only (``-e KEY``); ``env`` holds only the values that must be injected into
    the docker process environment (explicit ``--env KEY=VALUE`` literals), which the
    caller applies so they never appear on the command line. Passthrough vars are
    forwarded by name and inherited from the environment, so they carry no value here.

    Raises ValueError if a required mount source is missing or a ``-v`` spec is
    malformed.
    """
    args = ["run", "--rm"]

    if manifest.interactive and ctx.is_tty:
        args.append("-it")

    if opts.name:
        args += ["--name", opts.name]

    user_env = {}
    if opts.user is not None:
        args += ["-u", opts.user]
    elif manifest.remap_user and ctx.host_uid is not None:
        # run the remapping entrypoint as root
        args += ["-u", "0:0", "-e", "SANDBOX_UID", "-e", "SANDBOX_GID"]
        user_env["SANDBOX_UID"] = str(ctx.host_uid)
        user_env["SANDBOX_GID"] = str(ctx.host_gid)
    elif manifest.user:
        args += ["-u", manifest.user]

    mounts: list[Mount] = []  # sources expanded to host paths

    workdir = None
    if manifest.workdir_mount and manifest.workdir_mount.enabled:
        container_path = expand_path(manifest.workdir_mount.container_path, ctx)
        # A Windows host path isn't a valid container path.
        if container_path == ctx.cwd and ctx.windows:
            container_path = f"/opt/{safe_basename(ctx.cwd)}"
        cwd_mount = Mount(src=ctx.cwd, dst=container_path)
        mounts.append(cwd_mount)
        if not ctx.windows:
            mounts += find_git_dir_mounts(cwd_mount)
        if manifest.workdir_mount.set_workdir:
            workdir = container_path

    cli_mounts = [parse_mount_spec(raw) for raw in opts.mounts]
    for mount in [*manifest.mounts, *cli_mounts]:
        src = expand_path(mount.src, ctx)
        if not Path(src).exists():
            if mount.required:
                raise ValueError(f"mount source does not exist: {src}")
            continue
        expanded = replace(mount, src=src)
        mounts.append(expanded)
        if mount.symlink_mounting_mode and not ctx.windows:
            mounts += find_symlink_mounts(expanded)

    # --mount, unlike -v, has no trouble with a colon in a path (e.g. C:\)
    for mount in mounts:
        spec = f"type=bind,source={mount.src},target={mount.dst}"
        if mount.ro:
            spec += ",readonly"
        args += ["--mount", spec]

    run_names, run_env = assemble_env(manifest, opts, ctx.env)
    for key in run_names:
        args += ["-e", key]

    if workdir:
        args += ["-w", workdir]

    args.append(manifest.tag)

    command = opts.command or manifest.command
    if command:
        args += command

    return args, {**run_env, **user_env}


def launch(
    manifest: Manifest,
    opts: Options,
    ctx: Context,
    docker: DockerClient,
    out=sys.stdout,
    err=sys.stderr,
) -> int:
    """Build if needed, then run (or print on --dry-run). Returns an exit code."""
    try:
        run_args, run_env = assemble_run_args(manifest, opts, ctx)
    except ValueError as exc:
        print(f"sandbox: {exc}", file=err)
        return 1

    for i, arg in enumerate(run_args):
        if arg == "--mount":
            print(f"sandbox: mount {run_args[i + 1]}", file=err)

    # --dry-run prints the run command without touching docker, so it works without
    # a daemon and without (re)building. Only env var names appear (the values are
    # passed through the environment), so this never prints secrets.
    if opts.dry_run:
        print(shlex.join([docker.binary, *run_args]), file=out)
        return 0

    current = source_hash(manifest.context_dir)
    label = docker.image_label(manifest.tag)
    missing = label is None
    needs_build = opts.rebuild or missing or label != current

    if needs_build and opts.no_build:
        if missing:
            print(
                f"sandbox: image {manifest.tag} is missing and --no-build was given",
                file=err,
            )
            return 1
        needs_build = False

    if needs_build:
        code = docker.build(
            manifest.tag,
            manifest.context_dir,
            manifest.dockerfile,
            opts.rebuild,
            {LABEL_KEY: current},
        )
        if code != 0:
            print(f"sandbox: build failed for {manifest.tag}", file=err)
            return code

    return docker.exec_run(run_args, run_env)
