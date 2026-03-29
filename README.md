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
- Generic numeric parameter sweeps with repeated `--range PARAM:START:END:STEP`
- Dynamic command help sourced from OpenAPI parameter descriptions
- Pure Python runtime for easy packaging on Windows, macOS, and Linux

## Install

Published package install from PyPI:

```bash
pipx install amentum-cli
```

Published package install from PyPI with `uv`:

```bash
uv tool install amentum-cli
```

Local development install:

```bash
python -m pip install -e .
```

Local development install with `uv` from this repository:

```bash
uv tool install .
```

If `uv tool install amentum-cli` fails with "package was not found in the registry", the package has not been published to PyPI yet. Use `uv tool install .` from the repository checkout, or publish a tagged release first.

Standalone binaries are produced by GitHub Actions releases for:

- Windows
- macOS
- Linux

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

Example request:

```bash
amentum gravity egm2008 geoid-height \
  --latitude -33.86 \
  --longitude 151.21
```

Range expansion over any numeric parameter:

```bash
amentum geomag wmmhr \
  --longitude 151.21 \
  --altitude 10 \
  --year 2026 \
  --month 3 \
  --day 29 \
  --range latitude:-90:90:30
```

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

## Updating Specs

Refresh the vendored OpenAPI documents:

```bash
python scripts/update_openapi_specs.py
```

Those files are the runtime source of truth for generated commands and help text.

## Tests

```bash
python -m unittest discover -s tests -v
```

Live smoke test against the deployed APIs:

```bash
AMENTUM_API_KEY=YOUR_API_KEY PYTHONPATH=src python tests/live_smoke.py
```

Optional subset:

```bash
AMENTUM_API_KEY=YOUR_API_KEY AMENTUM_LIVE_SMOKE_SERVICES=gravity,ocean PYTHONPATH=src python tests/live_smoke.py
```

## Release Automation

CI runs on pushes and pull requests across Windows, macOS, and Linux.

Tagged releases (`v*`) run unit tests, build:

- source distribution
- wheel
- standalone binaries

and publish those artifacts to a versioned GitHub Release.

If the repository has these secrets configured, release automation also:

- runs `tests/live_smoke.py` against the live APIs using `AMENTUM_API_KEY`
- publishes the built distributions to PyPI using `PYPI_API_TOKEN`
