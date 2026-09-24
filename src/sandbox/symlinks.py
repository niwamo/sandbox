"""Find mounts for ``follow_symlinks``.

If ``~/.claude/settings.json`` links to ``/home/me/dotfiles/settings.json``,
we mount ``/home/me/dotfiles/settings.json`` at ``/home/me/dotfiles/settings.json``
in the container and leave the symlink as-is.

See "Following symlinks" in the README.
"""

import os
import posixpath
from enum import Enum
from pathlib import PurePosixPath


class FollowSymlinkMode(str, Enum):
    FILE = "file"
    DIR = "dir"


def find_symlink_mounts(
    src: str, dst: str, mode: FollowSymlinkMode
) -> list[tuple[str, str]]:
    """Find the mount definitions necessary for symlinks under ``src`` to work.

    ``src`` is a host directory that will be mounted at ``dst`` in the container.
    Every symlink under it that would be broken in the container gets its target
    mounted. ``mode`` picks whether a linked file is mounted by itself or its
    parent directory is mounted.

    Returns a list of ``(host_path, container_path)`` pairs.
    """
    mounts: dict[str, str] = {}  # container path -> host path
    # Container dirs whose contents match the host; links into them already work.
    already_mounted = [posixpath.normpath(dst)]
    seen: set[str] = set()
    to_scan = [(src, dst)]

    while to_scan:
        host_dir, container_dir = to_scan.pop(0)
        real_dir = os.path.realpath(host_dir)
        if real_dir in seen:
            continue
        seen.add(real_dir)

        for dirpath, dirnames, filenames in os.walk(host_dir):
            rel = os.path.relpath(dirpath, host_dir).replace(os.sep, "/")
            for name in dirnames + filenames:
                link = os.path.join(dirpath, name)
                if not os.path.islink(link) or not os.path.exists(link):
                    continue  # not a link, or broken on the host

                # where the link points, as seen on the host and in the container
                target = os.readlink(link)
                host_target = os.path.join(dirpath, target)
                container_target = posixpath.normpath(
                    posixpath.join(container_dir, rel, target)
                )
                if any(
                    PurePosixPath(container_target).is_relative_to(c)
                    for c in already_mounted
                ):
                    continue  # already resolves inside a mount

                if mode is FollowSymlinkMode.DIR and not os.path.isdir(host_target):
                    host_target = os.path.dirname(host_target)
                    container_target = posixpath.dirname(container_target)

                if container_target in mounts:
                    continue  # already mounted
                if PurePosixPath(dst).is_relative_to(container_target):
                    continue  # would hide the original mount

                host_path = os.path.realpath(host_target)
                mounts[container_target] = host_path
                if os.path.isdir(host_path):
                    # the new mount may hold links of its own
                    already_mounted.append(container_target)
                    to_scan.append((host_path, container_target))

    return [(host, container) for container, host in mounts.items()]
