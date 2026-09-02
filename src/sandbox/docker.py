"""A Docker shim."""

import os
import subprocess
from typing import Protocol

from sandbox.staleness import LABEL_KEY


class DockerClient(Protocol):
    """The docker boundary that the orchestration depends on.

    Declared as a Protocol so both the real ``Docker`` and the test fake satisfy it
    structurally, without the fake needing to subclass anything.
    """

    binary: str

    def image_label(self, tag: str) -> str | None:
        """Value of the ``sb.source-hash`` label on ``tag``.

        Returns ``None`` when the image does not exist, and ``""`` when it exists
        but has no label (e.g. built by an older ``sb``); both make the caller
        rebuild so the label gets stamped.
        """
        ...

    def build(
        self,
        tag: str,
        context_dir: str,
        dockerfile: str,
        force: bool = False,
        labels: dict[str, str] | None = None,
    ) -> int: ...

    def exec_run(
        self, run_args: list[str], env: dict[str, str] | None = None
    ) -> int: ...


class Docker:
    def __init__(self, binary: str = "docker"):
        self.binary = binary

    def image_label(self, tag: str) -> str | None:
        """The ``sb.source-hash`` label on ``tag``, or None if it does not exist.

        A present-but-absent label comes back as ``""`` (older docker emits the
        literal ``<no value>`` for a missing map key, which we normalize). The
        caller treats both ``None`` and ``""`` as "needs a build".
        """
        template = f'{{{{index .Config.Labels "{LABEL_KEY}"}}}}'
        result = subprocess.run(
            [self.binary, "inspect", "-f", template, tag],
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            return None
        value = result.stdout.strip()
        return "" if value == "<no value>" else value

    def build(
        self,
        tag: str,
        context_dir: str,
        dockerfile: str,
        force: bool = False,
        labels: dict[str, str] | None = None,
    ) -> int:
        """Build ``tag`` from ``context_dir``; return docker's exit code.

        ``labels`` are stamped on the image with ``--label`` so the caller can
        record the source hash it was built from and skip later no-op rebuilds
        (BuildKit applies ``--label`` to the output image even on a cache hit).
        """
        cmd = [self.binary, "build", "-t", tag, "-f", dockerfile]
        if labels:
            for key, value in labels.items():
                cmd += ["--label", f"{key}={value}"]
        if force:
            cmd.append("--no-cache")
        cmd.append(".")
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
