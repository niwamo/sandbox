"""Find mounts for ``symlink_mounting_mode``.

If ``~/.claude/settings.json`` links to ``/home/me/dotfiles/settings.json``,
we mount ``/home/me/dotfiles/settings.json`` at ``/home/me/dotfiles/settings.json``
in the container and leave the symlink as-is.

See "Following symlinks" in docs/manifest.md.
"""

import os
import posixpath
from pathlib import PurePosixPath

from sandbox.manifest import Mount, SymlinkMountingMode


def find_symlink_mounts(mount: Mount) -> list[Mount]:
    """Find the mounts necessary for symlinks under ``mount.src`` to work.

    ``mount.src`` is a host directory that will be mounted at ``mount.dst`` in the
    container. Every symlink under it that would be broken in the container gets its
    target mounted. ``mount.symlink_mounting_mode`` picks whether a linked file is
    mounted by itself or its parent directory is mounted.
    """
    mounts: list[Mount] = []
    mount_targets: set[str] = set()  # container paths of the mounts found
    mount_parent_dirs = mount.symlink_mounting_mode is SymlinkMountingMode.DIR
    # Container dirs whose contents match the host; links into them already work.
    already_mounted = [posixpath.normpath(mount.dst)]
    seen: set[str] = set()
    to_scan = [mount]

    while to_scan:
        mount_to_scan = to_scan.pop(0)
        real_dir = os.path.realpath(mount_to_scan.src)
        if real_dir in seen:
            continue
        seen.add(real_dir)

        for dirpath, dirnames, filenames in os.walk(mount_to_scan.src):
            rel = os.path.relpath(dirpath, mount_to_scan.src).replace(os.sep, "/")
            for name in dirnames + filenames:
                link = os.path.join(dirpath, name)
                if not os.path.islink(link) or not os.path.exists(link):
                    continue  # not a link, or broken on the host

                # where the link points, as seen on the host and in the container
                target = os.readlink(link)
                host_target = os.path.join(dirpath, target)
                container_target = posixpath.normpath(
                    posixpath.join(mount_to_scan.dst, rel, target)
                )
                if any(
                    PurePosixPath(container_target).is_relative_to(c)
                    for c in already_mounted
                ):
                    continue  # already resolves inside a mount

                if mount_parent_dirs and not os.path.isdir(host_target):
                    host_target = os.path.dirname(host_target)
                    container_target = posixpath.dirname(container_target)

                if container_target in mount_targets:
                    continue  # already mounted
                if PurePosixPath(mount.dst).is_relative_to(container_target):
                    continue  # would hide the original mount

                host_path = os.path.realpath(host_target)
                new_mount = Mount(host_path, container_target, mount.ro)
                mounts.append(new_mount)
                mount_targets.add(container_target)
                if os.path.isdir(host_path):
                    # the new mount may hold links of its own
                    already_mounted.append(container_target)
                    to_scan.append(new_mount)

    return mounts
