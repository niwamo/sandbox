# sandbox

`sb` defines, manages, and launches sandbox environments for agents and/or
development via a container backend (`docker`). It builds container images --
which are rebuilt when their definition changes -- and runs them with the
current working directory mounted, along with selected mounts and environment
variables carried over from the host. Per-image mounts and environment variables
are configurable via a manifest.

It is distributed as a Python CLI installable with `pipx` or `uv`, e.g.:

```sh
pipx install git+https://github.com/niwamo/sandbox
sb <image> [options] [-- <container command...>]
```

It comes with default sandbox image definitions (see `images/`).

## Sandbox definitions

The core `sb` command is `sb <sandbox image name>` which finds, builds (if
necessary), and launches a sandbox from the requested sandbox definition.

A sandbox definition is a directory containing a `Dockerfile` (mandatory) and a
`manifest.json` (optional). Additional, arbitrary files may be included in the
directory for use by the `Dockerfile`.

`sb` looks for sandbox definitions in several places. In order of descending
precedence:

- the dir pointed to by the `SANDBOX_IMAGES_DIR` environment variable
- a `.sandbox/` in the current working directory, which may itself be an image
  dir, or a directory of image dirs. (It cannot be both.)
- an `images/` directory in the current working directory
- the `images/` dir sitting next to the `uv` or `pipx`-managed install, or --
  for an editable/source-tree install -- this repo's `images/`

Because the local roots (`.sandbox/` and `images/` under the cwd) precede the
packaged defaults, a project can override a built-in image.

For un-named, repo-specific sandbox definitions, place a `Dockerfile` (and,
optionally, a `manifest.json` and other files) in `.sandbox/`. That sandbox can
be invoked with `sb .`.

## Install

From a checkout or a git URL:

```
pipx install .
# or
uv tool install .
# or directly from the repo
pipx install git+https://github.com/niwamo/sandbox
```

`docker` must be installed and the current user must have access to the daemon.

## Usage

```
sb <image> [options] [-- <container command...>]
```

Running `sb claude` builds `niwamo/claude:latest` if it is missing or out of
date, then drops you into the container with the working directory mounted.

### Options

| Option                       | Meaning                                                                  |
| ---------------------------- | ------------------------------------------------------------------------ |
| `-r`, `--rebuild`            | force a rebuild, ignoring the staleness check                            |
| `--no-build`                 | never build; error if the image is missing                               |
| `-e`, `--env KEY[=VAL]`      | add an env var; a bare `KEY` forwards the host value if set (repeatable) |
| `--all-env`                  | forward the entire host environment (except `PATH`, `HOME`, `HOSTNAME`)  |
| `-v`, `--mount SRC:DST[:ro]` | add a bind mount on top of the manifest's (repeatable)                   |
| `-u`, `--user`               | override the container user                                              |
| `--name`                     | set the container name                                                   |
| `--dry-run`                  | print the assembled `docker` command instead of running it               |
| trailing `-- ...`            | command to run in the container (overrides the manifest default)         |

Layering, lowest to highest precedence: manifest defaults, then `--all-env`,
then `--env`/`--mount` (additive), then `--user`. Env vars listed for
passthrough (in the manifest or as a bare `--env KEY`) are dropped when they are
unset on the host.

Forwarded environment variables are passed to docker by name only (`-e KEY`),
never as `-e KEY=VALUE`, so their values never appear on the `docker` command
line or in the process listing. Passthrough and `--all-env` vars are inherited
from the environment docker runs in; only an explicit `--env KEY=VALUE` value is
injected into that environment (still by name on the command line).

`--dry-run` prints the `docker run` command (env vars by name only, so no
secrets are printed) and touches neither the daemon nor the image, so it is a
safe way to see what `sb` would do.

## Manifest schema

Each image directory may contain a `manifest.json` that declares the container
user, extra mounts, and host env vars to pass through. The manifest and all of
its fields are optional; an image with only a `Dockerfile` uses all defaults.

| Field             | Type                    | Default                | Meaning                                                        |
| ----------------- | ----------------------- | ---------------------- | -------------------------------------------------------------- |
| `name`            | string                  | directory name         | image short name                                               |
| `tag`             | string                  | `niwamo/<name>:latest` | full image tag                                                 |
| `context`         | string                  | `"."`                  | build context, relative to the manifest dir                    |
| `dockerfile`      | string                  | `"Dockerfile"`         | Dockerfile path, relative to the context                       |
| `user`            | string \| null          | `null`                 | value for `docker -u`; `null` means the image default (root)   |
| `remap_user`      | bool                    | `true`                 | remap the image's user to the host UID/GID                     |
| `mounts`          | array                   | `[]`                   | bind mounts (see below)                                        |
| `env_passthrough` | array of string         | `[]`                   | host env var names to forward when set                         |
| `workdir_mount`   | object \| null          | enabled                | how the working dir is mounted (see below); `null` disables it |
| `command`         | array of string \| null | `null`                 | default container command                                      |
| `interactive`     | bool                    | `true`                 | add `-it` (dropped automatically when stdin is not a TTY)      |

A `mounts` entry:

| Field                   | Type                        | Default    | Meaning                                                        |
| ----------------------- | --------------------------- | ---------- | -------------------------------------------------------------- |
| `src`                   | string                      | (required) | host path; supports `~`, `${VAR}`, `{cwd}`, `{basename}`       |
| `dst`                   | string                      | (required) | container path                                                 |
| `ro`                    | bool                        | `false`    | mount read-only                                                |
| `required`              | bool                        | `false`    | error if the source is missing; otherwise the mount is skipped |
| `symlink_mounting_mode` | `"file"` \| `"dir"` \| null | `null`     | find and mount symlink targets under `src` (see below)         |

### Following symlinks

A bind mount copies symlinks as-is, and the container resolves them against its
own filesystem. A link that is absolute, or relative but pointing outside the
mounted directory, is therefore broken in the container -- e.g.
`~/.claude/settings.json` symlinked into a dotfiles repo.

With `symlink_mounting_mode`, `sb` scans the mount source for such links and
mounts each link's host target at the path the link resolves to inside the
container. The link itself is unchanged. Mounted directories are scanned in
turn, so links within links are followed too. Symlink-driven mounts inherit the
parent mount's `ro` setting.

Allowed values for `symlink_mounting_mode`:

- `"file"`: mount the link target exactly. Breaks programs that update files by
  writing a temp file and renaming it over the original (fails with `EBUSY`).
- `"dir"`: for a link to a file, mount the target's parent directory, so
  rename-style updates work. Increases filesystem exposure.

The following symlinks are always skipped: links broken on the host, links that
resolve within the mount, and links to `/`, or to an ancestor of `dst`.

The `workdir_mount` object:

| Field            | Type   | Default | Meaning                                               |
| ---------------- | ------ | ------- | ----------------------------------------------------- |
| `enabled`        | bool   | `true`  | mount the working directory                           |
| `container_path` | string | `{cwd}` | where to mount it (see below)                         |
| `set_workdir`    | bool   | `true`  | also set the container working directory to that path |

By default, the working directory is mounted at its host path. Paths in the
container then match the host's. On Windows hosts, `sb` mounts the working
directory at `/opt/{basename}` instead.

`{basename}` is the working directory's name. It's sanitized: if the name is
empty, `.`/`..`, or contains characters outside `A-Za-z0-9._-`, it falls back to
`workspace` (so you get `/opt/workspace`).

Example (`images/claude/manifest.json`):

```json
{
  "name": "claude",
  "mounts": [
    { "src": "~/.claude", "dst": "/home/ubuntu/.claude", "required": false, "symlink_mounting_mode": "dir" },
    { "src": "~/.claude.json", "dst": "/home/ubuntu/.claude.json", "required": false }
  ],
  "env_passthrough": ["CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_API_KEY"]
}
```

## Local images

A project can define its own sandbox(es) in a `.sandbox/` directory at the
project root. This keeps dev-environment files out of the project root proper,
the same way `.github/` or `.vscode/` do. `.sandbox/` can be used two ways (but
not both at once):

- **A single, unnamed image**: If `.sandbox/` contains a `Dockerfile`, it is
  treated as a single local image, launched with `sb .`. The sandbox `name` will
  default to the project directory's basename.
- **A registry of named images**: If `.sandbox` does not contain a `Dockerfile`,
  it is treated like `images/`: an image like `.sandbox/claude/Dockerfile` will
  be found and launched with `sb claude`.

## `sb` launch process

1. Resolve the manifest: for `sb .`, load it from `.sandbox/`; otherwise search
   the image roots (see "Sandbox definitions") in order for `<image>/`.
1. Check staleness: fingerprint the build context (a SHA-256 over every file's
   content) and compare it to the `sb.source-hash` label stamped on the image at
   the last build. Build only if the image is missing, the label is absent
   (older `sb` build), or the fingerprint has changed.
1. Build if the image is missing, stale, or `--rebuild` was given (unless
   `--no-build`).
1. Assemble the `docker run` arguments from the manifest plus CLI options,
   expanding `~`/`${VAR}`/`{cwd}`/`{basename}` on the host.
1. Run the container (or, with `--dry-run`, print the command).

## How-to: add an image

1. Create `images/<name>/` with a `Dockerfile`.
1. Optionally add a `manifest.json` to override defaults (extra mounts, a
   container user, env passthrough). An image that needs only defaults needs no
   manifest at all.
1. Run `sb <name>`.

## How-to: define a project-specific sandbox

1. Create `.sandbox/` at the project root with a `Dockerfile`. Optionally add a
   `manifest.json` to override defaults (see "Local images" above).
1. Run `sb .`.

## How-to: run the tests

```
pipx install tox
tox run
```

The tests inject a fake docker boundary, so they exercise the full launch
pipeline without building or running anything.
