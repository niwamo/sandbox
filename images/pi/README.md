# pi

A container with the [pi](https://pi.dev) coding agent CLI pre-installed,
launched via `sb pi`.

## Authentication

Set `OPENROUTER_API_KEY` on the host and it is forwarded into the container. On
startup the image's entrypoint writes it to pi's credential store
(`~/.pi/agent/auth.json`, the same file `/login` uses), so pi is authenticated
with OpenRouter without any interactive login. Other providers already present
in that file are preserved.

```
export OPENROUTER_API_KEY=sk-or-...
sb pi
```

If `OPENROUTER_API_KEY` is unset, pi falls back to whatever credentials are in
the mounted config (e.g. added earlier with `/login`).

## Persistence

One host directory is mounted so config, credentials, and session history
survive across runs:

- `~/.pi` -> pi's agent config (`agent/settings.json`), auth, trust decisions,
  and sessions

The mount is optional: if the directory does not exist on the host it is skipped
(docker would otherwise create it as root). To enable persistence, create it
once:

```
mkdir -p ~/.pi
```
