# Contributing

## Changelog

Pull requests that change `src/` must update `CHANGELOG.md`.

## How-to: release

Open a pull request on `main` that:

1. Renames `## Unreleased` in `CHANGELOG.md` to `## <version> - <YYYY-MM-DD>`
   and adds a new, empty `## Unreleased` above it.
1. Sets `version` in `pyproject.toml` to the new version.

Once the PR is merged, CI tags the commit on `main` as `v<version>`.

A pull request may also add `CHANGELOG.md` sections for past releases, up to the
version on `main`.

## How-to: run the tests

```
pipx install tox
tox run
```
