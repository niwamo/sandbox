"""A stand-in for the docker boundary so the orchestration can be tested without a
docker daemon. It records the calls made and returns canned results.
"""


class FakeDocker:
    def __init__(self, created=None, build_code=0, run_code=0):
        self.binary = "docker"
        self._created = created
        self._build_code = build_code
        self._run_code = run_code
        self.calls = []

    def image_created(self, tag):
        self.calls.append(("inspect", tag))
        return self._created

    def build(self, tag, context_dir, dockerfile):
        self.calls.append(("build", tag, context_dir, dockerfile))
        return self._build_code

    def exec_run(self, run_args, env=None):
        self.calls.append(("run", run_args, env))
        return self._run_code
