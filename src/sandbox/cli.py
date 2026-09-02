"""Command-line entry point for ``sandbox``."""

import argparse
import os
import shutil
import sys
from pathlib import Path

from sandbox.docker import Docker
from sandbox.manifest import (
    discover_images,
    find_manifest_dir,
    load_manifest,
    resolve_image_roots,
)
from sandbox.run import Context, Options, launch, safe_basename


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sb",
        description="Launch a docker dev container for the working directory.",
    )
    parser.add_argument(
        "image", help="image to launch (a directory under images/ or .sandbox/), or '.'"
    )
    parser.add_argument(
        "-r", "--rebuild", action="store_true", help="force rebuild, ignoring staleness"
    )
    parser.add_argument(
        "--no-build",
        action="store_true",
        help="never build; error if the image is missing",
    )
    parser.add_argument(
        "-e",
        "--env",
        action="append",
        default=[],
        metavar="KEY[=VAL]",
        help="extra env var; bare KEY forwards the host value if set (repeatable)",
    )
    parser.add_argument(
        "--all-env", action="store_true", help="forward the entire host environment"
    )
    parser.add_argument(
        "-v",
        "--mount",
        action="append",
        default=[],
        metavar="SRC:DST[:ro]",
        help="extra bind mount, added to the manifest's (repeatable)",
    )
    parser.add_argument("-u", "--user", help="override the container user")
    parser.add_argument("--name", help="container name")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="print the assembled docker command instead of running it",
    )
    parser.epilog = "Pass a container command after a literal -- separator."
    return parser


def main(argv=None) -> int:
    if argv is None:
        argv = sys.argv[1:]

    # Everything after the first literal "--" is the container command. We split it
    # off ourselves rather than use argparse.REMAINDER, which would otherwise swallow
    # our own options (e.g. --dry-run) into the command.
    if "--" in argv:
        sep = argv.index("--")
        head, command = argv[:sep], argv[sep + 1 :]
    else:
        head, command = argv, []

    args = build_parser().parse_args(head)

    if args.image == ".":
        cwd = Path.cwd()
        manifest = load_manifest(cwd / ".sandbox", safe_basename(str(cwd)))
        if manifest is None:
            dockerfile = cwd / ".sandbox" / "Dockerfile"
            print(f"sandbox: {dockerfile} not found", file=sys.stderr)
            return 2
    else:
        image_roots = resolve_image_roots()
        manifest_dir = find_manifest_dir(image_roots, args.image)
        manifest = (
            load_manifest(manifest_dir, args.image)
            if manifest_dir is not None
            else None
        )
        if manifest is None:
            available = ", ".join(discover_images(image_roots)) or "(none found)"
            print(f"sandbox: unknown image '{args.image}'", file=sys.stderr)
            print(f"available images: {available}", file=sys.stderr)
            return 2

    opts = Options(
        rebuild=args.rebuild,
        no_build=args.no_build,
        env=args.env,
        all_env=args.all_env,
        mounts=args.mount,
        user=args.user,
        name=args.name,
        dry_run=args.dry_run,
        command=command,
    )
    ctx = Context(
        cwd=os.getcwd(),
        env=dict(os.environ),
        is_tty=sys.stdin.isatty(),
        windows=os.name == "nt",
        host_uid=os.getuid() if hasattr(os, "getuid") else None,
        host_gid=os.getgid() if hasattr(os, "getgid") else None,
    )

    docker = Docker()
    if not opts.dry_run and shutil.which(docker.binary) is None:
        print(
            f"sandbox: {docker.binary} is not installed or not on PATH", file=sys.stderr
        )
        return 1

    return launch(manifest, opts, ctx, docker)


if __name__ == "__main__":
    sys.exit(main())
