# omp

A container with the [omp](https://omp.sh) coding agent (Oh My Pi)
pre-installed, launched via `sb omp`.

## Authentication

Set `OPENROUTER_API_KEY` on the host and it is forwarded into the container. omp
reads OpenRouter's key straight from that environment variable, so it is
authenticated on startup without any interactive login.

```
export OPENROUTER_API_KEY=sk-or-...
sb omp
```

Unlike the pi image, omp keeps provider credentials in a binary store
(`~/.omp/agent/agent.db`) rather than a JSON file, so there is nothing to
materialize on startup: the forwarded env var is the whole story. Any
credentials you add interactively with `/login` are written to that store and
persist through the mount below.

## Persistence

One host directory is mounted so config, credentials, and session history
survive across runs:

- `~/.omp` -> omp's agent config (`agent/config.yml`, `agent/models.yml`),
  credential store (`agent/agent.db`), and sessions

The mount is optional: if the directory does not exist on the host it is skipped
(docker would otherwise create it as root). To enable persistence, create it
once:

```
mkdir -p ~/.omp
```
