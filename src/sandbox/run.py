"""Orchestration: assemble the docker command from a manifest plus CLI options, then
build (if stale) and run.

``assemble_run_args`` is a pure function of explicit inputs (manifest, options, and a
Context carrying cwd/env/tty/os) so it can be tested directly without touching the
real environment or a docker daemon.
"""

import shlex
import sys
from dataclasses import dataclass, field
from pathlib import Path

from sandbox.docker import DockerClient
from sandbox.manifest import Manifest, Mount
from sandbox.staleness import LABEL_KEY, source_hash
from sandbox.symlinks import find_symlink_mounts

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


def expand_vars(text: str, env: dict) -> str:
    """Expand ``${VAR}`` references using ``env`` (missing vars become empty)."""
    out = []
    i = 0
    while i < len(text):
        if text[i : i + 2] == "${":
            end = text.find("}", i + 2)
            if end == -1:
                out.append(text[i:])
                break
            out.append(env.get(text[i + 2 : end], ""))
            i = end + 1
        else:
            out.append(text[i])
            i += 1
    return "".join(out)


def expand_path(value: str, ctx: Context) -> str:
    """Expand ``{cwd}``, ``{basename}``, leading ``~``, and ``${VAR}`` in a path."""
    out = value.replace("{cwd}", ctx.cwd).replace("{basename}", safe_basename(ctx.cwd))
    if out.startswith("~"):
        home = ctx.env.get("HOME") or ctx.env.get("USERPROFILE") or ""
        out = home + out[1:]
    return expand_vars(out, ctx.env)


def to_host_mount_path(path: str, windows: bool) -> str:
    """Translate a Windows path to the form Docker Desktop expects for ``-v``."""
    if not windows:
        return path
    translated = path.replace("\\", "/")
    if len(translated) >= 2 and translated[1] == ":" and translated[0].isalpha():
        translated = "/" + translated[0].lower() + translated[2:]
    return translated


def parse_mount_spec(spec: str) -> tuple[str, str, bool]:
    """Parse ``SRC:DST[:ro|:rw]`` into (src, dst, ro).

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
    return body[:sep], body[sep + 1 :], ro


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

    workdir = None
    if manifest.workdir_mount and manifest.workdir_mount.enabled:
        container_path = expand_path(manifest.workdir_mount.container_path, ctx)
        host = to_host_mount_path(ctx.cwd, ctx.windows)
        args += ["-v", f"{host}:{container_path}"]
        if manifest.workdir_mount.set_workdir:
            workdir = container_path

    for mount in manifest.mounts:
        spec = _resolve_mount(mount, ctx)
        if spec is None:
            continue
        args += ["-v", spec]
        if mount.follow_symlinks and not ctx.windows:
            src = expand_path(mount.src, ctx)
            for host, dst in find_symlink_mounts(src, mount.dst, mount.follow_symlinks):
                args += ["-v", f"{host}:{dst}" + (":ro" if mount.ro else "")]

    for raw in opts.mounts:
        src, dst, ro = parse_mount_spec(raw)
        spec = _resolve_mount(Mount(src=src, dst=dst, ro=ro, required=True), ctx)
        args += ["-v", spec]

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


def _resolve_mount(mount: Mount, ctx: Context) -> str | None:
    """Expand a mount source and return its ``host:dst[:ro]`` spec.

    Returns None (skip) when an optional source is missing; raises when a required
    source is missing.
    """
    src = expand_path(mount.src, ctx)
    if not Path(src).exists():
        if mount.required:
            raise ValueError(f"mount source does not exist: {src}")
        return None
    host = to_host_mount_path(src, ctx.windows)
    spec = f"{host}:{mount.dst}"
    if mount.ro:
        spec += ":ro"
    return spec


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
