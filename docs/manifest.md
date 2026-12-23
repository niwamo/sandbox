# Manifest

Each image directory may contain a `manifest.json` that declares the container
user, extra mounts, and host env vars to pass through. The manifest and all of
its fields are optional; an image with only a `Dockerfile` uses all defaults.

- `name` (string, defaults to the directory name): image short name
- `tag` (string, default `niwamo/<name>:latest`): full image tag
- `context` (string, default `"."`): build context, relative to the manifest dir
- `dockerfile` (string, default `"Dockerfile"`): Dockerfile path, relative to
  the context
- `user` (string or null, default `null`): value for `docker -u`; `null` means
  the image default (root)
- `remap_user` (bool, default `true`): remap the image's user to the host
  UID/GID
- `mounts` (array, default `[]`): bind mounts (see below)
- `env_passthrough` (array of string, default `[]`): host env var names to
  forward when set
- `workdir_mount` (object or null, enabled by default): how the working dir is
  mounted (see below); `null` disables it
- `command` (array of string or null, default `null`): default container command
- `interactive` (bool, default `true`): add `-it` (dropped automatically when
  stdin is not a TTY)

## Mounts

A `mounts` entry:

- `src` (string, required): host path; supports `~`, `${VAR}`, `{cwd}`,
  `{basename}`
- `dst` (string, required): container path
- `ro` (bool, default `false`): mount read-only
- `required` (bool, default `false`): error if the source is missing; otherwise
  the mount is skipped
- `symlink_mounting_mode` (`"file"`, `"dir"` or null, default `null`): find and
  mount symlink targets under `src` (see below)

## Following symlinks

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

## Working directory mount

The `workdir_mount` object:

- `enabled` (bool, default `true`): mount the working directory
- `container_path` (string, default `{cwd}`): where to mount it (see below)
- `set_workdir` (bool, default `true`): also set the container working directory
  to that path

By default, the working directory is mounted at its host path. Paths in the
container then match the host's. On Windows hosts, `sb` mounts the working
directory at `/opt/{basename}` instead.

`{basename}` is the working directory's name. It's sanitized: if the name is
empty, `.`/`..`, or contains characters outside `A-Za-z0-9._-`, it falls back to
`workspace` (so you get `/opt/workspace`).

## Example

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
