# Developing amentum-cli

This document is for maintainers and contributors working on the repository itself. End-user installation and usage remain in [README.md](/home/iwan/projects/jabiru/amentum-cli/README.md).

## Local Setup

Use [`uv`](https://docs.astral.sh/uv/getting-started/installation/) for local development.

Install from a local checkout:

```bash
uv tool install .
```

For active local development, prefer an editable install so code changes are picked up without reinstalling:

```bash
uv tool install --editable .
```

If you already installed with `uv tool install .`, reinstall after changes with:

```bash
uv tool install --reinstall .
```

You do not need to manually clear the `uv` cache for that workflow; `--reinstall` already implies a refresh.

## OpenAPI Specs

The CLI command surface and command help are generated from the vendored OpenAPI documents in [`src/amentum_cli/specs`](/home/iwan/projects/jabiru/amentum-cli/src/amentum_cli/specs).

Refresh the vendored OpenAPI documents with:

```bash
uv run scripts/update_openapi_specs.py
```

Those files are the runtime source of truth for generated commands and help text.

## Tests

Run the unit test suite:

```bash
uv run python -m unittest discover -s tests -v
```

Run the live smoke test against deployed APIs:

```bash
AMENTUM_API_KEY=YOUR_API_KEY uv run python tests/live_smoke.py
```

Run a subset of live smoke services:

```bash
AMENTUM_API_KEY=YOUR_API_KEY AMENTUM_LIVE_SMOKE_SERVICES=gravity,ocean uv run python tests/live_smoke.py
```

## CI

This repository uses two GitHub Actions workflows:

- [`.github/workflows/ci.yml`](/home/iwan/projects/jabiru/amentum-cli/.github/workflows/ci.yml)
  Runs on pull requests targeting `main` and manual dispatch. It executes the unit test matrix on Windows, macOS, and Linux across Python 3.11, 3.12, and 3.13. It then validates that `AMENTUM_API_KEY` is configured before running the live smoke test. The live smoke step is scoped to `geomag` via `AMENTUM_LIVE_SMOKE_SERVICES=geomag`.
- [`.github/workflows/release.yml`](/home/iwan/projects/jabiru/amentum-cli/.github/workflows/release.yml)
  Runs when a tag matching `v*` is pushed. It runs unit tests, validates `AMENTUM_API_KEY`, runs the live smoke test, builds the Python package, builds standalone binaries, and creates a versioned GitHub Release.

## Release Setup

Tagged releases (`v*`) produce:

- source distribution
- wheel
- standalone binaries for Windows, macOS, and Linux

Release behavior depends on repository secrets:

- `AMENTUM_API_KEY`
  Required for `tests/live_smoke.py` against the deployed APIs. The workflow fails if it is unset or empty.

To publish a GitHub Release with source and binary artifacts:

1. Add the required GitHub secret.
   Add `AMENTUM_API_KEY` if you want live API smoke tests during releases.
2. Push a release tag.
   Example:

```bash
git tag v0.1.0
git push origin v0.1.0
```

After that, the release workflow will build artifacts and create the GitHub Release.

## Release Failure Recovery

If the release workflow fails:

1. Inspect the failed run in the GitHub Actions UI and determine whether the failure is transient or requires a code/config change.
2. If the tagged commit is still correct and the failure was transient, rerun the failed jobs from the Actions UI.
3. If the failure requires a fix, delete the tag locally and on GitHub, push the fix, then recreate and push the tag.

Example recovery flow:

```bash
git tag -d v0.1.0
git push origin :refs/tags/v0.1.0

# commit and push the fix on main first

git tag v0.1.0
git push origin v0.1.0
```

The current release workflow is intentionally tag-driven, so the tag push happens before the build is proven green. If you want the opposite flow, add a manual `workflow_dispatch` release job that builds from a selected commit and only creates the tag after the workflow succeeds.
