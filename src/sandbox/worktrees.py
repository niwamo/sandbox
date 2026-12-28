"""Find mounts for a working directory that is a linked git worktree.

See "Git worktrees" in docs/mounts.md.
"""

import os
import posixpath

from sandbox.manifest import Mount


def find_git_dir_mounts(workdir: Mount) -> list[Mount]:
    """Find mounts required by the worktree in ``workdir``.

    A linked worktree (or a submodule checkout) has a ``.git`` file, not a
    directory. Its ``gitdir: <path>`` line points to the worktree's private git dir,
    whose ``commondir`` file names the repository's shared git dir.

    Returns the shared git dir's mount, plus the private git dir's when it is outside
    the shared one. Returns an empty list when ``workdir.src`` isn't a linked worktree
    or its pointer can't be followed.
    """
    pointer = os.path.join(workdir.src, ".git")
    if not os.path.isfile(pointer):
        return []  # a regular checkout, or not a repository
    try:
        with open(pointer, encoding="utf-8") as f:
            first_line = f.readline().strip()
    except OSError:
        return []
    if not first_line.startswith("gitdir:"):
        return []
    gitdir = first_line.removeprefix("gitdir:").strip()

    # join() keeps an absolute path as-is and resolves a relative one
    private = Mount(
        os.path.normpath(os.path.join(workdir.src, gitdir)),
        posixpath.normpath(posixpath.join(workdir.dst, gitdir)),
        workdir.ro,
    )
    shared = private  # without a commondir file, the private dir is the whole repo
    try:
        with open(os.path.join(private.src, "commondir"), encoding="utf-8") as f:
            commondir = f.read().strip()
        shared = Mount(
            os.path.normpath(os.path.join(private.src, commondir)),
            posixpath.normpath(posixpath.join(private.dst, commondir)),
            workdir.ro,
        )
    except OSError:
        pass

    if not os.path.isdir(shared.src):
        return []
    if private == shared or private.src.startswith(shared.src + os.sep):
        return [shared]
    return [shared, private]
