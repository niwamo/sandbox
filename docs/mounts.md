# Mounts

Besides the mounts you list in the [manifest](manifest.md) or with `--mount`,
`sb` mounts the working directory, symlink targets, and the git data of
worktrees and submodules.

## Working directory

By default, the working directory is mounted at its host path. Paths in the
container then match the host's. On Windows hosts, `sb` mounts the working
directory at `/opt/{basename}` instead.

The manifest's `workdir_mount` field changes where it's mounted, or turns the
mount off.

## Symlinks

If a container-mounted directory contains symlinks to host files outside the
container mount, the symlinks will fail inside the container. If configured,
`sb` prevents this scenario by discovering and auto-mounting symlink targets.

`sb` scans the mount source for symlinks and mounts each link's target inside
the container. This process is repeated for the new mounts that are discovered
until all symlinks are ensured to resolve inside the container.

Symlink-driven mounts inherit the parent mount's `ro` setting. This doesn't
happen on Windows hosts.

Allowed values for `symlink_mounting_mode`:

- `"file"`: mount the link target exactly. Breaks programs that update files by
  writing a temp file and renaming it over the original (fails with `EBUSY`).
- `"dir"`: for a link to a file, mount the target's parent directory, so
  rename-style updates work. Increases filesystem exposure.
- null (not provided): symlinks are not discovered or auto-mounted.

The following symlinks are always skipped: links broken on the host, links that
resolve within the mount, and links to `/`, or to an ancestor of `dst`.

## Git worktrees

In a linked git worktree (`git worktree add`) or a submodule checkout, `.git` is
a file that points to git data outside the working directory. Without that data,
git commands in the container fail. `sb` discovers this scenario and mounts the
true git directory.

With an absolute pointer, the git data is mounted at its host path. With a
relative pointer, it's mounted at the same position relative to the working
directory's container path.

This doesn't happen on Windows hosts.

Note: because other worktrees in the same repo are not mounted, running
`git worktree prune` in the container would delete their metadata.
