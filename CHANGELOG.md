# Changelog

## Unreleased

## 1.3.0 - 2026-12-28

### Added

- When the working directory is a linked git worktree or a submodule checkout,
  `sb` also mounts the git data that its `.git` file points to.
- `sb` prints each mount to stderr at launch.

### Changed

- The working directory is mounted at its host path by default. It used to be
  mounted at `/opt/{basename}`, which is still used on Windows.
- `sb` passes bind mounts to docker as `--mount` rather than `-v`. Windows host
  paths are no longer rewritten to `/c/...`.
- The manifest mount field `follow_symlinks` was renamed to
  `symlink_mounting_mode`. Old manifests must be updated.

## 1.2.0 - 2026-09-23

### Added

- Manifest mount entries support `follow_symlinks` to mount the targets of
  symlinks that would otherwise be broken in the container.
- The `claude` image follows symlinks under `~/.claude`.

## 1.1.0 - 2026-09-01

### Added

- `sb <image>` looks for image manifests in the working directory's `.sandbox/`
  and `images/`. `sb .` launches the sandbox in `.sandbox/` (if there is only
  one).

### Changed

- `sb <image>` searches every image root. It used to search only the first root
  it found.

### Removed

- The PowerShell module.

## 1.0.0 - 2026-08-14

### Added

- `sb <image>`: builds the image if it's missing or its definition changed, then
  runs it with the working directory mounted, plus the mounts and env vars from
  its `manifest.json`.
- Images for claude, codeql, gemini, omp, opencode, packer-build, pi, and pydev.
- `remap_user`: remaps the image's user to the host UID/GID.
- A PowerShell module with the same behavior as `sb`.
