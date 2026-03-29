from __future__ import annotations

import io
import json
import os
from datetime import UTC, datetime, timedelta

from amentum_cli.cli import run


def _future_atmosphere_timestamp() -> tuple[str, ...]:
    target = datetime.now(UTC) + timedelta(hours=43)
    minute = (target.minute // 10) * 10
    target = target.replace(minute=minute, second=0, microsecond=0)
    return (
        "--year",
        str(target.year),
        "--month",
        str(target.month),
        "--day",
        str(target.day),
        "--hour",
        str(target.hour),
        "--minute",
        str(target.minute),
    )


def _cases() -> list[tuple[str, list[str]]]:
    return [
        (
            "gravity",
            [
                "gravity",
                "egm2008",
                "geoid-height",
                "--latitude",
                "-33.86",
                "--longitude",
                "151.21",
                "--refresh",
            ],
        ),
        (
            "geomag",
            [
                "geomag",
                "wmmhr",
                "--latitude",
                "-33.86",
                "--longitude",
                "151.21",
                "--altitude",
                "10",
                "--year",
                "2026",
                "--month",
                "3",
                "--day",
                "29",
                "--refresh",
            ],
        ),
        (
            "ocean",
            [
                "ocean",
                "gebco",
                "--latitude",
                "-33.86",
                "--longitude",
                "151.21",
                "--refresh",
            ],
        ),
        (
            "avrad",
            [
                "avrad",
                "cari7",
                "ambient-dose",
                "--altitude",
                "11",
                "--latitude",
                "-33.86",
                "--longitude",
                "151.21",
                "--year",
                "2025",
                "--month",
                "3",
                "--day",
                "29",
                "--utc",
                "12",
                "--particle",
                "total",
                "--refresh",
            ],
        ),
        (
            "atmosphere",
            [
                "atmosphere",
                "wam",
                "--latitude",
                "-33.86",
                "--longitude",
                "151.21",
                "--altitude",
                "300",
                *_future_atmosphere_timestamp(),
                "--refresh",
            ],
        ),
    ]


def main() -> int:
    api_key = os.environ.get("AMENTUM_API_KEY")
    if not api_key:
        raise SystemExit("AMENTUM_API_KEY is required for the live smoke test.")

    selected = {
        item.strip()
        for item in os.environ.get("AMENTUM_LIVE_SMOKE_SERVICES", "").split(",")
        if item.strip()
    }

    for service, argv in _cases():
        if selected and service not in selected:
            continue
        stdout = io.StringIO()
        stderr = io.StringIO()
        exit_code = run(argv, out=stdout, err=stderr)
        if exit_code != 0:
            raise SystemExit(
                f"Live smoke test failed for {service}: exit={exit_code}, stderr={stderr.getvalue().strip()}"
            )
        try:
            payload = json.loads(stdout.getvalue())
        except json.JSONDecodeError as exc:
            raise SystemExit(f"Live smoke test returned invalid JSON for {service}") from exc
        if payload in ({}, [], None):
            raise SystemExit(f"Live smoke test returned an empty payload for {service}")
        print(f"{service}: ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
