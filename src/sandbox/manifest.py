"""Resolve sandbox definitions and manifests."""

import importlib.resources
import json
import os
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

DOCKER_USER = "niwamo"

# per-project image definition, invoked with `sb .` OR a dir of image dirs
LOCAL_MANIFEST_DIR = ".sandbox"


class SymlinkMountingMode(str, Enum):
    FILE = "file"
    DIR = "dir"


@dataclass
class Mount:
    src: str
    dst: str
    ro: bool = False
    required: bool = False
    symlink_mounting_mode: SymlinkMountingMode | None = None


@dataclass
class WorkdirMount:
    enabled: bool = True
    container_path: str = "{cwd}"
    set_workdir: bool = True


@dataclass
class Manifest:
    name: str
    context_dir: str  # absolute path to the build context
    dockerfile: str  # relative to context_dir
    tag: str
    user: str | None
    remap_user: bool
    mounts: list[Mount]
    env_passthrough: list[str]
    workdir_mount: WorkdirMount | None
    command: list[str] | None
    interactive: bool


def resolve_image_roots() -> list[Path]:
    """Return candidate images-root directories, in descending precedence.

    Order: ``SANDBOX_IMAGES_DIR`` override, then ``.sandbox/`` in the CWD (unless it's
    a single local image), then ``images/`` in the CWD, then the packaged defaults --
    the copy bundled inside an installed wheel, or an ``images/`` dir found relative to
    this file's location.
    """
    roots = []

    override = os.environ.get("SANDBOX_IMAGES_DIR")
    if override:
        roots.append(Path(override))

    local = Path.cwd() / LOCAL_MANIFEST_DIR
    # .sandbox/ can be an image definition or an image root, not both
    if not (local / "Dockerfile").is_file():
        roots.append(local)

    roots.append(Path.cwd() / "images")
    roots.append(Path(str(importlib.resources.files("sandbox"))) / "images")
    if dev := _nearby_images_root():
        roots.append(dev)

    return [root for root in roots if root.is_dir()]


def _nearby_images_root() -> Path | None:
    """An ``images/`` dir found relative to this file.

    Covers an editable/source-tree install (e.g. ``pip install -e .``).
    """
    here = Path(__file__).resolve()
    repo = here.parents[2]
    candidate = repo / "images"
    if candidate.is_dir():
        return candidate


def discover_images(image_roots: list[Path]) -> list[str]:
    """Return the sorted, deduped names of image dirs across all roots.

    Every image needs a Dockerfile; a manifest.json is optional (a missing one means
    all defaults), so the Dockerfile is what marks a directory as an image.
    """
    names = set()
    for root in image_roots:
        if not root.is_dir():
            continue
        for child in root.iterdir():
            if child.is_dir() and (child / "Dockerfile").is_file():
                names.add(child.name)
    return sorted(names)


def find_manifest_dir(image_roots: list[Path], name: str) -> Path | None:
    """First ``root/name`` with a Dockerfile, searching roots in order, or None."""
    for root in image_roots:
        image_dir = root / name
        if not (image_dir / "Dockerfile").is_file():
            continue
        return image_dir
    return None


def load_manifest(root: Path, name: str) -> Manifest | None:
    """Load the manifest for ``name`` from ``root``.

    Returns None if ``root`` has no Dockerfile.
    """
    if not (root / "Dockerfile").is_file():
        return None
    manifest_path = root / "manifest.json"
    data = json.loads(manifest_path.read_text()) if manifest_path.is_file() else {}
    return _build_manifest(data, root, name)


def _build_manifest(data: dict, image_dir: Path, dir_name: str) -> Manifest:
    name = data.get("name", dir_name)
    context = data.get("context", ".")
    context_dir = str((image_dir / context).resolve())

    tag = data.get("tag", f"{DOCKER_USER}/{name}:latest")

    mounts = [
        Mount(
            src=m["src"],
            dst=m["dst"],
            ro=m.get("ro", False),
            required=m.get("required", False),
            symlink_mounting_mode=SymlinkMountingMode(m["symlink_mounting_mode"])
            if m.get("symlink_mounting_mode")
            else None,
        )
        for m in data.get("mounts", [])
    ]

    workdir_mount = _build_workdir_mount(data.get("workdir_mount", {}))

    return Manifest(
        name=name,
        context_dir=context_dir,
        dockerfile=data.get("dockerfile", "Dockerfile"),
        tag=tag,
        user=data.get("user"),
        remap_user=data.get("remap_user", True),
        mounts=mounts,
        env_passthrough=list(data.get("env_passthrough", [])),
        workdir_mount=workdir_mount,
        command=data.get("command"),
        interactive=data.get("interactive", True),
    )


def _build_workdir_mount(value) -> WorkdirMount | None:
    """``null`` disables the working-dir mount; a missing key uses defaults."""
    if value is None:
        return None
    default = WorkdirMount()
    return WorkdirMount(
        enabled=value.get("enabled", default.enabled),
        container_path=value.get("container_path", default.container_path),
        set_workdir=value.get("set_workdir", default.set_workdir),
    )
