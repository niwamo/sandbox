# opencode

A container with the [opencode](https://opencode.ai) CLI pre-installed, launched
via `sb opencode`.

## Authentication

Set `OPENROUTER_API_KEY` on the host and it is forwarded into the container. On
startup the image's entrypoint writes it to opencode's credential store
(`~/.local/share/opencode/auth.json`, the same file `/connect` uses), so
opencode is authenticated with OpenRouter without any interactive login. Other
providers already present in that file are preserved.

```
export OPENROUTER_API_KEY=sk-or-...
sb opencode
```

If `OPENROUTER_API_KEY` is unset, opencode falls back to whatever credentials
are in the mounted config (e.g. added earlier with `/connect`).

## Persistence

Two host directories are mounted so config and session history survive across
runs:

- `~/.config/opencode` -> opencode's global config
- `~/.local/share/opencode` -> auth, sessions, and project data

These mounts are optional: if a directory does not exist on the host it is
skipped (docker would otherwise create it as root). To enable persistence,
create them once:

```
mkdir -p ~/.config/opencode ~/.local/share/opencode
```
