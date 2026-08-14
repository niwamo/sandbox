"""Content-based image-vs-source staleness.

Staleness is decided by comparing a fingerprint of the build context against a
label stamped on the image at build time (``sb.source-hash``; see ``docker.py``).

The label is based solely on file *contents*, not mtimes. It survives BuildKit
cache-hit builds, which reuse the cached image verbatim and leave ``.Created``
unchanged but still apply ``--label`` to the output image, so the stamped hash
advances and the next launch stays cached.
"""

import hashlib
from pathlib import Path

# Docker label carrying the source hash of the context the image was built from.
LABEL_KEY = "sb.source-hash"


def source_hash(build_dir: str) -> str:
    """SHA-256 over the content of every file under ``build_dir``.

    Paths are taken relative to ``build_dir``, rendered POSIX-style, and sorted,
    so the digest is independent of traversal order and of where the context
    lives on disk. Only regular files contribute (matching what ``docker build``
    sends as the context).
    """
    root = Path(build_dir)
    digest = hashlib.sha256()
    paths = sorted(p for p in root.rglob("*") if p.is_file())
    for path in paths:
        rel = path.relative_to(root).as_posix()
        digest.update(rel.encode())
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()
