# amentum-cli

`amentum-cli` is a cross-platform command line client for the Amentum APIs:

- `https://ocean.amentum.io/openapi.json`
- `https://atmosphere.amentum.io/openapi.json`
- `https://avrad.amentum.io/openapi.json`
- `https://geomag.amentum.io/openapi.json`
- `https://gravity.amentum.io/openapi.json`

The CLI command surface and command help are generated from the vendored OpenAPI documents in [`src/amentum_cli/specs`](/home/iwan/projects/jabiru/amentum-cli/src/amentum_cli/specs). The intended maintenance workflow is:

1. Update the OpenAPI specs.
2. Rebuild/release the CLI.
3. The CLI help and endpoint documentation stay aligned with the spec.

## Features

- Shared API key stored in a local config file
- Disk-backed response cache
- `--refresh` flag to bypass cache
- Latitude/longitude range sweeps for `atmosphere`, `geomag`, `gravity`, and `ocean`
- Coordinate-grid expansion when both latitude and longitude ranges are supplied
- Async multi-request execution with CLI progress output on stderr
- Dynamic command help sourced from OpenAPI parameter descriptions
- Required/optional parameter markers generated from OpenAPI metadata
- Pure Python runtime for easy packaging on Windows, macOS, and Linux

## Install

Use [`uv`](https://docs.astral.sh/uv/getting-started/installation/) for both installation and day-to-day development. This README assumes `uv` is installed and does not document `pip`, `pipx`, or direct `python -m pip` workflows.

```bash
uv tool install "amentum-cli @ git+https://github.com/amentumspace/amentum-cli.git@main"
```

For a pinned release, replace `main` with a tag:

```bash
uv tool install "amentum-cli @ git+https://github.com/amentumspace/amentum-cli.git@v0.1.0"
```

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

Standalone binaries are produced by GitHub Actions releases for:

- Windows
- macOS
- Linux

To use a standalone binary instead of installing via `uv`:

1. Open the latest GitHub Release and download the artifact for your platform.
2. Extract the archive if needed.
3. Put the binary somewhere on your `PATH`, or run it directly from the extracted directory.

Examples:

```bash
# macOS / Linux
./amentum --help

# Windows PowerShell
.\amentum.exe --help
```

The standalone binaries use the same config file and `AMENTUM_API_KEY` environment variable as the `uv`-installed CLI.

## Configuration

Store the shared API key:

```bash
amentum config set-api-key YOUR_API_KEY
```

Show the config file location:

```bash
amentum config path
```

Environment override:

```bash
AMENTUM_API_KEY=YOUR_API_KEY amentum gravity egm2008 geoid-height --latitude 10 --longitude 20
```

## Usage

List available commands:

```bash
amentum --help
amentum ocean --help
amentum gravity egm2008 geoid-height --help
```

Generated command help marks each option as required or optional from the vendored OpenAPI spec. For range-capable services, help text also documents that multi-request runs emit objects with `parameters`, `response`, and `from_cache`.

Example request:

```bash
amentum gravity egm2008 geoid-height \
  --latitude -33.86 \
  --longitude 151.21
```

Latitude sweep:

```bash
amentum geomag wmmhr \
  --longitude 151.21 \
  --altitude 10 \
  --year 2026 \
  --month 3 \
  --day 29 \
  --range latitude:-90:90:30
```

Latitude/longitude grid sweep:

```bash
amentum gravity egm2008 geoid-height \
  --range latitude:-20:20:20 \
  --range longitude:140:160:20
```

`--range` is only supported for `latitude` and `longitude` on `atmosphere`, `geomag`, `gravity`, and `ocean`. `avrad` operations do not support range expansion.

Bypass the cache:

```bash
amentum ocean gebco --latitude 0 --longitude 120 --refresh
```

JSON lines output for sweeps:

```bash
amentum geomag wmmhr \
  --longitude 151.21 \
  --altitude 10 \
  --year 2026 \
  --month 3 \
  --day 29 \
  --range latitude:-90:90:30 \
  --format jsonl
```

Single requests print the raw API response body. Multi-request runs print envelopes that include:

- `parameters`: the request parameters used for that call
- `response`: the API response payload
- `from_cache`: whether that item came from the local cache

When at least one response is served from cache, the CLI also prints a cache notice on stderr.

## Updating Specs

Refresh the vendored OpenAPI documents:

```bash
uv run scripts/update_openapi_specs.py
```

Those files are the runtime source of truth for generated commands and help text.

## Tests

```bash
uv run python -m unittest discover -s tests -v
```

Live smoke test against the deployed APIs:

```bash
AMENTUM_API_KEY=YOUR_API_KEY uv run python tests/live_smoke.py
```

Optional subset:

```bash
AMENTUM_API_KEY=YOUR_API_KEY AMENTUM_LIVE_SMOKE_SERVICES=gravity,ocean uv run python tests/live_smoke.py
```

## Release Automation

This repository uses two GitHub Actions workflows:

- [`.github/workflows/ci.yml`](/home/iwan/projects/jabiru/amentum-cli/.github/workflows/ci.yml)
  Runs on pull requests targeting `main` and manual dispatch. It executes the unit test matrix on Windows, macOS, and Linux across Python 3.11, 3.12, and 3.13, then requires `AMENTUM_API_KEY` to be configured before running the live smoke test.
- [`.github/workflows/release.yml`](/home/iwan/projects/jabiru/amentum-cli/.github/workflows/release.yml)
  Runs when a tag matching `v*` is pushed. It runs unit tests, requires `AMENTUM_API_KEY` before the live smoke test, builds the Python package, builds standalone binaries, and creates a versioned GitHub Release.

Tagged releases (`v*`) produce:

- source distribution
- wheel
- standalone binaries for Windows, macOS, and Linux

Release behavior depends on repository secrets:

- `AMENTUM_API_KEY`
  Required for `tests/live_smoke.py` against the deployed APIs. The workflow fails if it is unset or empty.

## Release Setup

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

If the release workflow fails:

1. Inspect the failed run in the GitHub Actions UI and identify whether the failure is transient or requires a code/config change.
2. If the tagged commit is still correct and the failure was transient, rerun the failed jobs from the Actions UI.
3. If the failure requires a fix, do not leave the release tag pointing at a bad commit. Delete the tag locally and on GitHub, push the fix, then recreate and push the tag.

Example recovery flow:

```bash
git tag -d v0.1.0
git push origin :refs/tags/v0.1.0

# commit and push the fix on main first

git tag v0.1.0
git push origin v0.1.0
```

The current release workflow is intentionally tag-driven, so the tag push happens before the build is proven green. That is not reversible within the existing workflow. If you want the opposite flow, add a manual `workflow_dispatch` release job that builds from a selected commit and only creates the tag after the workflow succeeds.
