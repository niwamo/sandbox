# Usage

```
sb <image> [options] [-- <container command...>]
```

Running `sb claude` builds `niwamo/claude:latest` if it is missing or out of
date, then drops you into the container with the working directory mounted.

## Options

| Option                       | Meaning                                                                  |
| ---------------------------- | ------------------------------------------------------------------------ |
| `-r`, `--rebuild`            | force a rebuild, ignoring the staleness check                            |
| `--no-build`                 | never build; error if the image is missing                               |
| `-e`, `--env KEY[=VAL]`      | add an env var; a bare `KEY` forwards the host value if set (repeatable) |
| `--all-env`                  | forward the entire host environment (except `PATH`, `HOME`, `HOSTNAME`)  |
| `-v`, `--mount SRC:DST[:ro]` | add a bind mount on top of the manifest's (repeatable)                   |
| `-u`, `--user`               | override the container user                                              |
| `--name`                     | set the container name                                                   |
| `--dry-run`                  | print the assembled `docker` command instead of running it               |
| trailing `-- ...`            | command to run in the container (overrides the manifest default)         |

Layering, lowest to highest precedence: manifest defaults, then `--all-env`,
then `--env`/`--mount` (additive), then `--user`. Env vars listed for
passthrough (in the manifest or as a bare `--env KEY`) are dropped when they are
unset on the host.

Forwarded environment variables are passed to docker by name only (`-e KEY`),
never as `-e KEY=VALUE`, so their values never appear on the `docker` command
line or in the process listing. Passthrough and `--all-env` vars are inherited
from the environment docker runs in; only an explicit `--env KEY=VALUE` value is
injected into that environment (still by name on the command line).

`--dry-run` prints the `docker run` command (env vars by name only, so no
secrets are printed) and touches neither the daemon nor the image, so it is a
safe way to see what `sb` would do.

## Launch process

1. Resolve the manifest: for `sb .`, load it from `.sandbox/`; otherwise search
   the image roots (see [Sandbox definitions](images.md)) in order for
   `<image>/`.
1. Check staleness: fingerprint the build context (a SHA-256 over every file's
   content) and compare it to the `sb.source-hash` label stamped on the image at
   the last build. Build only if the image is missing, the label is absent
   (older `sb` build), or the fingerprint has changed.
1. Build if the image is missing, stale, or `--rebuild` was given (unless
   `--no-build`).
1. Assemble the `docker run` arguments from the manifest plus CLI options,
   expanding `~`/`${VAR}`/`{cwd}`/`{basename}` on the host.
1. Print each mount to stderr.
1. Run the container (or, with `--dry-run`, print the command).
