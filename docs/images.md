# Sandbox definitions

The core `sb` command is `sb <sandbox image name>` which finds, builds (if
necessary), and launches a sandbox from the requested sandbox definition.

A sandbox definition is a directory containing a `Dockerfile` (mandatory) and a
`manifest.json` (optional). Additional, arbitrary files may be included in the
directory for use by the `Dockerfile`.

`sb` looks for sandbox definitions in several places. In order of descending
precedence:

- the dir pointed to by the `SANDBOX_IMAGES_DIR` environment variable
- a `.sandbox/` in the current working directory, which may itself be an image
  dir, or a directory of image dirs. (It cannot be both.)
- an `images/` directory in the current working directory
- the `images/` dir sitting next to the `uv` or `pipx`-managed install, or --
  for an editable/source-tree install -- this repo's `images/`

Because the local roots (`.sandbox/` and `images/` under the cwd) precede the
packaged defaults, a project can override a built-in image.

## Local images

A project can define its own sandbox(es) in a `.sandbox/` directory at the
project root. This keeps dev-environment files out of the project root proper,
the same way `.github/` or `.vscode/` do. `.sandbox/` can be used two ways (but
not both at once):

- **A single, unnamed image**: If `.sandbox/` contains a `Dockerfile`, it is
  treated as a single local image, launched with `sb .`. The sandbox `name` will
  default to the project directory's basename.
- **A registry of named images**: If `.sandbox` does not contain a `Dockerfile`,
  it is treated like `images/`: an image like `.sandbox/claude/Dockerfile` will
  be found and launched with `sb claude`.

## How-to: add an image

1. Create `images/<name>/` with a `Dockerfile`.
1. Optionally add a `manifest.json` to override defaults (extra mounts, a
   container user, env passthrough). An image that needs only defaults needs no
   manifest at all.
1. Run `sb <name>`.

## How-to: define a project-specific sandbox

1. Create `.sandbox/` at the project root with a `Dockerfile`. Optionally add a
   `manifest.json` to override defaults (see "Local images" above).
1. Run `sb .`.
