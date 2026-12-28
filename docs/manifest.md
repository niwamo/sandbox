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
  mount symlink targets under `src` (see [Symlinks](mounts.md#symlinks))

## Working directory mount

The `workdir_mount` object:

- `enabled` (bool, default `true`): mount the working directory
- `container_path` (string, default `{cwd}`): where to mount it (see
  [Working directory](mounts.md#working-directory))
- `set_workdir` (bool, default `true`): also set the container working directory
  to that path

`{basename}` is the working directory's name. It's sanitized: if the name is
empty, `.`/`..`, or contains characters outside `A-Za-z0-9._-`, it falls back to
`workspace`.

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
