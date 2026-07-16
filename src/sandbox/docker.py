"""A Docker shim."""

import os
import subprocess
from typing import Protocol

from .staleness import parse_docker_time


class DockerClient(Protocol):
    """The docker boundary that the orchestration depends on.

    Declared as a Protocol so both the real ``Docker`` and the test fake satisfy it
    structurally, without the fake needing to subclass anything.
    """

    binary: str

    def image_created(self, tag: str) -> float | None: ...

    def build(
        self, tag: str, context_dir: str, dockerfile: str, force: bool
    ) -> int: ...

    def exec_run(
        self, run_args: list[str], env: dict[str, str] | None = None
    ) -> int: ...


class Docker:
    def __init__(self, binary: str = "docker"):
        self.binary = binary

    def image_created(self, tag: str) -> float | None:
        """Epoch seconds the image was built, or None if it does not exist."""
        result = subprocess.run(
            [self.binary, "inspect", "-f", "{{.Created}}", tag],
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            return None
        return parse_docker_time(result.stdout)

    def build(
        self, tag: str, context_dir: str, dockerfile: str, force: bool = False
    ) -> int:
        """Build ``tag`` from ``context_dir``; return docker's exit code."""
        cmd = [self.binary, "build", "-t", tag, "-f", dockerfile, "."]
        if force:
            cmd.append("--no-cache")
        result = subprocess.run(cmd, cwd=context_dir)
        return result.returncode

    def exec_run(self, run_args: list[str], env: dict[str, str] | None = None) -> int:
        """Replace this process with ``docker <run_args>`` for a clean TTY handoff.

        ``env`` holds the values for the ``-e KEY`` flags in ``run_args``; they are
        merged into this process's environment so docker forwards them without the
        values ever appearing on the command line. On platforms without ``execvp``
        (Windows) fall back to a child process and return its exit code.
        """
        argv = [self.binary, *run_args]
        full_env = {**os.environ, **env} if env else None

        if hasattr(os, "execvp"):
            if full_env is None:
                os.execvp(self.binary, argv)
            else:
                os.execvpe(self.binary, argv, full_env)
        return subprocess.run(argv, env=full_env).returncode
