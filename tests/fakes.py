"""A stand-in for the docker boundary so the orchestration can be tested without a
docker daemon. It records the calls made and returns canned results.
"""


class FakeDocker:
    def __init__(self, label="", exists=True, build_code=0, run_code=0):
        self.binary = "docker"
        # "" means the image exists but has no sb.source-hash label (stale);
        # a real hash means it is up to date; see exists for the missing case.
        self._label = label
        self._exists = exists
        self._build_code = build_code
        self._run_code = run_code
        self.calls = []

    def image_label(self, tag):
        # Recorded as "inspect" to mirror the real client, which runs
        # `docker inspect -f ...` under the hood.
        self.calls.append(("inspect", tag))
        if not self._exists:
            return None  # image missing
        return self._label

    def build(self, tag, context_dir, dockerfile, force=False, labels=None):
        self.calls.append(("build", tag, context_dir, dockerfile, force, labels))
        return self._build_code

    def exec_run(self, run_args, env=None):
        self.calls.append(("run", run_args, env))
        return self._run_code
