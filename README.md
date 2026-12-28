# sandbox

`sb` defines, manages, and launches sandbox environments for agents and/or
development via a container backend (`docker`). It builds container images --
which are rebuilt when their definition changes -- and runs them with the
current working directory mounted, along with selected mounts and environment
variables carried over from the host. Per-image mounts and environment variables
are configurable via a manifest.

## Get started

Install `sb` from a checkout or a git URL:

```
pipx install .
# or
uv tool install .
# or directly from the repo
pipx install git+https://github.com/niwamo/sandbox
```

`docker` must be installed and the current user must have access to the daemon.

Launch one of the bundled images (see `images/`) with the working directory
mounted:

```
sb claude
```

To give a project its own sandbox, put a `Dockerfile` (and, optionally, a
`manifest.json`) in `.sandbox/` at the project root and run `sb .`.

## Documentation

- [Usage](docs/usage.md): options, env var forwarding, how a launch works
- [Sandbox definitions](docs/images.md): how `sb` finds definitions,
  project-specific sandboxes
- [Manifest](docs/manifest.md): the `manifest.json` schema
- [Mounts](docs/mounts.md): working directory, symlink, and git worktree mounts
- [Contributing](docs/contributing.md): tests, changelog, and releases
