from __future__ import annotations

import shutil
import urllib.request
from pathlib import Path

SPECS = {
    "atmosphere": "https://atmosphere.amentum.io/openapi.json",
    "avrad": "https://avrad.amentum.io/openapi.json",
    "geomag": "https://geomag.amentum.io/openapi.json",
    "gravity": "https://gravity.amentum.io/openapi.json",
    "ocean": "https://ocean.amentum.io/openapi.json",
}


def main() -> int:
    root = Path(__file__).resolve().parents[1] / "src" / "amentum_cli" / "specs"
    root.mkdir(parents=True, exist_ok=True)
    for name, url in SPECS.items():
        destination = root / f"{name}.openapi.json"
        with urllib.request.urlopen(url, timeout=60) as response:
            with destination.open("wb") as handle:
                shutil.copyfileobj(response, handle)
        print(f"Updated {destination}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
