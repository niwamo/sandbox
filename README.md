# sandbox

`sb` is a thin, manifest-driven wrapper around `docker`. It builds a per-tool
image from a bundled Dockerfile (rebuilding only when the source changed), then
runs it with the current working directory mounted, along with selected mounts
and environment variables carried over from the host.

It ships in two interchangeable forms with the same behavior:

- a Python tool installable with `pipx` or `uv`, exposing a `sb` command;
- a PowerShell module exposing the `Invoke-Sandbox` function (aliased `sb`).

Both read the same image definitions under `images/`, so an image defined once
works from either front end. An image is just a directory with a `Dockerfile`; a
`manifest.json` beside it is optional and only needed to override defaults.

## Layout

```
pyproject.toml          # Python project (installs the `sb` command)
src/sandbox/            # Python package
images/                 # image definitions (shared by both front ends)
  claude/{manifest.json,Dockerfile,...}
  gemini/{manifest.json,Dockerfile,...}
  ...
pwsh/Sandbox/           # PowerShell module (Sandbox.psd1 + Sandbox.psm1)
tests/                  # Python unittest suite (no docker daemon required)
```

The image definitions are resolved at runtime in this order: the
`SANDBOX_IMAGES_DIR` environment variable, then the copy packaged inside the
installed Python package, then a repo-root `images/` directory (for running from
a checkout). The PowerShell module resolves `images/` relative to the module
location, with the same `SANDBOX_IMAGES_DIR` override.

## Install

Python (from a checkout or a git URL):

```
pipx install .
# or
uv tool install .
# or directly from the repo
pipx install git+https://github.com/niwamo/sandbox
```

PowerShell:

```powershell
Import-Module ./pwsh/Sandbox/Sandbox.psd1
# or copy pwsh/Sandbox into a $env:PSModulePath directory and: Import-Module Sandbox
```

`docker` must be installed and the current user must have access to the daemon.

## Usage

```
sb <image> [options] [-- <container command...>]
```

```powershell
Invoke-Sandbox <image> [options] [-- <container command...>]
sb         <image> [options] [-- <container command...>]   # alias
```

Running `sb claude` builds `niwamo/claude:latest` if it is missing or out of
date, then drops you into the container with the working directory mounted.

### Options

| Option                       | PowerShell        | Meaning                                                                  |
| ---------------------------- | ----------------- | ------------------------------------------------------------------------ |
| `-r`, `--rebuild`            | `-Rebuild`        | force a rebuild, ignoring the staleness check                            |
| `--no-build`                 | `-NoBuild`        | never build; error if the image is missing                               |
| `-e`, `--env KEY[=VAL]`      | `-Env`            | add an env var; a bare `KEY` forwards the host value if set (repeatable) |
| `--all-env`                  | `-AllEnv`         | forward the entire host environment (except `PATH`, `HOME`, `HOSTNAME`)  |
| `-v`, `--mount SRC:DST[:ro]` | `-Mount`          | add a bind mount on top of the manifest's (repeatable)                   |
| `-u`, `--user`               | `-User`           | override the container user                                              |
| `--name`                     | `-Name`           | set the container name                                                   |
| `--dry-run`                  | `-DryRun`         | print the assembled `docker` command instead of running it               |
| trailing `-- ...`            | trailing `-- ...` | command to run in the container (overrides the manifest default)         |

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

Each image is a directory under `images/` containing a `Dockerfile`. It may also
contain a `manifest.json` that declares what used to be hardcoded in the
launcher: the container user, extra mounts, and which host env vars to carry
over. The manifest and all of its fields are optional; an image with only a
`Dockerfile` uses all defaults.

| Field             | Type                    | Default                | Meaning                                                        |
| ----------------- | ----------------------- | ---------------------- | -------------------------------------------------------------- |
| `name`            | string                  | directory name         | image short name                                               |
| `tag`             | string                  | `niwamo/<name>:latest` | full image tag                                                 |
| `context`         | string                  | `"."`                  | build context, relative to the manifest dir                    |
| `dockerfile`      | string                  | `"Dockerfile"`         | Dockerfile path, relative to the context                       |
| `user`            | string \| null          | `null`                 | value for `docker -u`; `null` means the image default (root)   |
| `mounts`          | array                   | `[]`                   | bind mounts (see below)                                        |
| `env_passthrough` | array of string         | `[]`                   | host env var names to forward when set                         |
| `workdir_mount`   | object \| null          | enabled                | how the working dir is mounted (see below); `null` disables it |
| `command`         | array of string \| null | `null`                 | default container command                                      |
| `interactive`     | bool                    | `true`                 | add `-it` (dropped automatically when stdin is not a TTY)      |

A `mounts` entry:

| Field      | Type   | Default    | Meaning                                                        |
| ---------- | ------ | ---------- | -------------------------------------------------------------- |
| `src`      | string | (required) | host path; supports `~`, `${VAR}`, `{cwd}`, `{basename}`       |
| `dst`      | string | (required) | container path                                                 |
| `ro`       | bool   | `false`    | mount read-only                                                |
| `required` | bool   | `false`    | error if the source is missing; otherwise the mount is skipped |

The `workdir_mount` object:

| Field            | Type   | Default           | Meaning                                                   |
| ---------------- | ------ | ----------------- | --------------------------------------------------------- |
| `enabled`        | bool   | `true`            | mount the working directory                               |
| `container_path` | string | `/opt/{basename}` | where to mount it; `{basename}` is the working dir's name |
| `set_workdir`    | bool   | `true`            | also set the container working directory to that path     |

`{basename}` is sanitized: if the working directory's name is empty, `.`/`..`,
or contains characters outside `A-Za-z0-9._-`, it falls back to `workspace` (so
you get `/opt/workspace`).

Example (`images/claude/manifest.json`):

```json
{
  "name": "claude",
  "user": "1000:1000",
  "mounts": [
    { "src": "~/.claude", "dst": "/home/ubuntu/.claude", "required": false },
    { "src": "~/.claude.json", "dst": "/home/ubuntu/.claude.json", "required": false }
  ],
  "env_passthrough": ["CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_API_KEY"]
}
```

## How the launch pipeline works

Both front ends follow the same steps (this is the normative contract):

1. Resolve the images root and load `images/<image>/` (its `manifest.json` if
   present, otherwise defaults).
1. Check staleness: fingerprint the build context (a SHA-256 over every file's
   content) and compare it to the `sb.source-hash` label stamped on the image at
   the last build. Build only if the image is missing, the label is absent
   (older `sb` build), or the fingerprint has changed.
1. Build if the image is missing, stale, or `--rebuild` was given (unless
   `--no-build`).
1. Assemble the `docker run` arguments from the manifest plus CLI options,
   expanding `~`/`${VAR}`/`{cwd}`/`{basename}` on the host.
1. Run the container (or, with `--dry-run`, print the command).

## Adding an image

1. Create `images/<name>/` with a `Dockerfile`.
1. Optionally add a `manifest.json` to override defaults (extra mounts, a
   container user, env passthrough). An image that needs only defaults needs no
   manifest at all.
1. Run `sb <name>`.

## Development

Run the Python test suite (no docker daemon needed):

```
pipx install tox
tox run
```

The tests inject a fake docker boundary, so they exercise the full launch
pipeline without building or running anything.
