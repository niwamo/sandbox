"""Portable image-vs-source staleness check.

Old versions compared ``docker history ... CreatedAt`` (via GNU ``date -f``)
against ``stat -c %Y`` of the build dir. Both are GNU-specific. Here we parse the
RFC3339 timestamp from ``docker inspect`` and compare it against the newest file
mtime anywhere in the build context, using only the standard library.
"""

from datetime import datetime
from pathlib import Path


def newest_source_mtime(build_dir: str) -> float:
    """Return the newest mtime (epoch seconds) of any file under ``build_dir``.

    Walking the whole tree (Dockerfile, install.sh, bashrc, manifest.json) is
    strictly better than the old single-dir mtime, which missed edits to files
    inside the directory on some platforms.
    """
    root = Path(build_dir)
    newest = root.stat().st_mtime
    for path in root.rglob("*"):
        if path.is_file():
            newest = max(newest, path.stat().st_mtime)
    return newest


def parse_docker_time(value: str) -> float:
    """Parse a docker ``.Created`` RFC3339 timestamp into epoch seconds.

    Docker emits nanosecond precision and a trailing ``Z`` (e.g.
    ``2023-11-15T12:34:56.789012345Z``), neither of which ``fromisoformat``
    accepts before Python 3.11, so we normalize both.
    """
    text = value.strip()

    timezone = ""
    if text.endswith("Z"):
        text = text[:-1]
        timezone = "+00:00"
    elif "+" in text[10:]:
        offset = text.index("+", 10)
        timezone = text[offset:]
        text = text[:offset]

    if "." in text:
        head, fraction = text.split(".", 1)
        text = head + "." + fraction[:6]

    return datetime.fromisoformat(text + timezone).timestamp()


def is_stale(image_created: float, build_dir: str) -> bool:
    """True when any source file is newer than the built image."""
    return newest_source_mtime(build_dir) > image_created
