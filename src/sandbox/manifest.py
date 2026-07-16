"""Load and validate per-image manifests, and resolve the images directory.

A manifest is a JSON file (``images/<name>/manifest.json``) that declares what was
previously hardcoded in the shell launcher: the container user, extra bind mounts,
host env vars to carry over, and how the working directory is mounted. See README.md
for the normative field reference.
"""

import importlib.resources
import json
import os
from dataclasses import dataclass
from pathlib import Path

DOCKER_USER = "niwamo"


@dataclass
class Mount:
    src: str
    dst: str
    ro: bool = False
    required: bool = False


@dataclass
class WorkdirMount:
    enabled: bool = True
    container_path: str = "/opt/{basename}"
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


def resolve_images_root() -> Path:
    """Find the images directory.

    Order: ``SANDBOX_IMAGES_DIR`` override, then the copy packaged inside the installed
    ``sandbox`` package, then a repo-root ``images/`` fallback for dev checkouts.
    """
    override = os.environ.get("SANDBOX_IMAGES_DIR")
    if override:
        return Path(override)

    packaged = Path(str(importlib.resources.files("sandbox"))) / "images"
    if packaged.is_dir():
        return packaged

    here = Path(__file__).resolve()
    for parent in here.parents:
        candidate = parent / "images"
        if candidate.is_dir():
            return candidate

    return packaged


def discover_images(images_root: Path) -> list[str]:
    """Return the sorted names of image dirs, identified by a Dockerfile.

    Every image needs a Dockerfile; a manifest.json is optional (a missing one means
    all defaults), so the Dockerfile is what marks a directory as an image.
    """
    if not images_root.is_dir():
        return []
    names = []
    for child in images_root.iterdir():
        if child.is_dir() and (child / "Dockerfile").is_file():
            names.append(child.name)
    return sorted(names)


def load_manifest(images_root: Path, name: str) -> Manifest | None:
    """Load the manifest for ``name``, or return None if there is no such image.

    An image is any directory with a Dockerfile. The manifest.json is optional: when
    it is absent we apply all defaults.
    """
    image_dir = images_root / name
    if not (image_dir / "Dockerfile").is_file():
        return None

    manifest_path = image_dir / "manifest.json"
    data = json.loads(manifest_path.read_text()) if manifest_path.is_file() else {}
    return _build_manifest(data, image_dir, name)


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
