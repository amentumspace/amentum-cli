from __future__ import annotations

import argparse
import io
import json
import os
import tempfile
import unittest
from unittest import mock

from amentum_cli.cli import _format_api_error, build_parser, run
from amentum_cli.http import ApiError
from amentum_cli.openapi import find_operation, load_operations


class _TtyStringIO(io.StringIO):
    def isatty(self) -> bool:
        return True


def _find_subparser(parser: argparse.ArgumentParser, *path: str) -> argparse.ArgumentParser:
    current = parser
    for segment in path:
        subparsers_action = next(
            action for action in current._actions if isinstance(action, argparse._SubParsersAction)
        )
        current = subparsers_action.choices[segment]
    return current


class CliTests(unittest.TestCase):
    def test_help_uses_openapi_content(self) -> None:
        parser = build_parser()
        help_text = parser.format_help()
        self.assertIn("ocean", help_text)
        self.assertIn("geomag", help_text)
        self.assertIn("avrad", help_text)
        self.assertNotIn("gravity", help_text)
        self.assertNotIn("atmosphere", help_text)

    def test_vendored_openapi_specs_load(self) -> None:
        operations = load_operations()
        self.assertTrue(operations)
        self.assertEqual({operation.service for operation in operations}, {"avrad", "geomag", "ocean"})

    def test_ocean_only_exposes_supported_endpoints(self) -> None:
        paths = {
            operation.endpoint_path
            for operation in load_operations()
            if operation.service == "ocean"
        }
        self.assertEqual(paths, {"/rtofs", "/gebco", "/nemo/bgc", "/nemo/phys"})

    def test_config_command_writes_api_key(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": temp_dir}, clear=False):
                stdout = io.StringIO()
                stderr = io.StringIO()
                exit_code = run(["config", "set-api-key", "abc123"], out=stdout, err=stderr)
                self.assertEqual(exit_code, 0)
                self.assertIn("Saved API key", stdout.getvalue())

    def test_config_show_redacts_api_key(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": temp_dir}, clear=False):
                run(["config", "set-api-key", "abc123"], out=io.StringIO(), err=io.StringIO())
                stdout = io.StringIO()
                stderr = io.StringIO()
                exit_code = run(["config", "show"], out=stdout, err=stderr)
                self.assertEqual(exit_code, 0)
                self.assertEqual(json.loads(stdout.getvalue()), {"api_key": "***redacted***"})
                self.assertNotIn("abc123", stdout.getvalue())

    def test_generated_operation_executes_request(self) -> None:
        with tempfile.TemporaryDirectory() as config_home, tempfile.TemporaryDirectory() as cache_home:
            environment = {
                "XDG_CONFIG_HOME": config_home,
                "XDG_CACHE_HOME": cache_home,
                "AMENTUM_API_KEY": "abc123",
                "TERM": "xterm-256color",
            }
            with mock.patch.dict(os.environ, environment, clear=False):
                mocked_result = {"ok": True}
                with mock.patch("amentum_cli.cli.execute_operation") as execute_operation:
                    execute_operation.return_value = {"from_cache": False, "payload": mocked_result}
                    stdout = io.StringIO()
                    stderr = io.StringIO()
                    exit_code = run(
                        [
                            "ocean",
                            "gebco",
                            "--latitude",
                            "10",
                            "--longitude",
                            "20",
                        ],
                        out=stdout,
                        err=stderr,
                    )
                self.assertEqual(exit_code, 0)
                self.assertEqual(json.loads(stdout.getvalue()), mocked_result)
                execute_operation.assert_called_once()

    def test_help_shows_required_and_optional_flags(self) -> None:
        parser = build_parser()
        geomag_help = _find_subparser(parser, "geomag", "wmmhr").format_help()
        avrad_help = _find_subparser(parser, "avrad", "route", "effective-dose").format_help()
        self.assertIn("Required.", geomag_help)
        self.assertIn("Optional.", avrad_help)
        self.assertIn("from_cache", geomag_help)

    def test_avrad_help_excludes_range_option(self) -> None:
        parser = build_parser()
        avrad_help = _find_subparser(parser, "avrad", "cari7", "effective-dose").format_help()
        self.assertNotIn("--range", avrad_help)

    def test_range_expansion_generates_multiple_requests_with_progress(self) -> None:
        with tempfile.TemporaryDirectory() as config_home, tempfile.TemporaryDirectory() as cache_home:
            environment = {
                "XDG_CONFIG_HOME": config_home,
                "XDG_CACHE_HOME": cache_home,
                "AMENTUM_API_KEY": "abc123",
                "TERM": "xterm-256color",
            }
            with mock.patch.dict(os.environ, environment, clear=False):
                calls: list[dict[str, object]] = []

                def fake_execute_operation(**kwargs: object) -> dict[str, object]:
                    calls.append(dict(kwargs))
                    return {"from_cache": False, "payload": {"ok": True}}

                with mock.patch(
                    "amentum_cli.cli.execute_operation",
                    new=fake_execute_operation,
                ):
                    stdout = io.StringIO()
                    stderr = _TtyStringIO()
                    exit_code = run(
                        [
                            "geomag",
                            "wmmhr",
                            "--altitude",
                            "10",
                            "--year",
                            "2026",
                            "--month",
                            "1",
                            "--day",
                            "1",
                            "--range",
                            "latitude:0:20:10",
                            "--range",
                            "longitude:20:30:10",
                        ],
                        out=stdout,
                        err=stderr,
                    )
                self.assertEqual(exit_code, 0)
                self.assertEqual(len(calls), 6)
                self.assertIn("6/6 requests", stderr.getvalue())

    def test_non_spatial_range_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as config_home, tempfile.TemporaryDirectory() as cache_home:
            environment = {
                "XDG_CONFIG_HOME": config_home,
                "XDG_CACHE_HOME": cache_home,
                "AMENTUM_API_KEY": "abc123",
            }
            with mock.patch.dict(os.environ, environment, clear=False):
                stdout = io.StringIO()
                stderr = io.StringIO()
                exit_code = run(
                    [
                        "geomag",
                        "wmmhr",
                        "--latitude",
                        "10",
                        "--longitude",
                        "20",
                        "--year",
                        "2026",
                        "--month",
                        "1",
                        "--day",
                        "1",
                        "--range",
                        "altitude:0:20:10",
                    ],
                    out=stdout,
                    err=stderr,
                )
                self.assertEqual(exit_code, 2)
                self.assertIn("Supported range parameters: latitude, longitude", stderr.getvalue())

    def test_api_error_output_is_pretty(self) -> None:
        operation = find_operation("ocean", ("gebco",))
        error = ApiError(
            "HTTP 403",
            status_code=403,
            url="https://ocean.amentum.io/gebco?latitude=10.0&longitude=20.0",
            detail={
                "error": "Invalid API key, or not subscribed to service. Please sign up at https://developer.amentum.io"
            },
        )
        rendered = _format_api_error(operation, error)
        self.assertIn("Request failed", rendered)
        self.assertIn("Service: ocean", rendered)
        self.assertIn("Operation: gebco", rendered)
        self.assertIn("HTTP status: 403 Forbidden", rendered)
        self.assertIn("Invalid API key", rendered)
        self.assertIn("Hint: check your API key", rendered)

    def test_empty_amentum_api_key_returns_usage_error(self) -> None:
        with tempfile.TemporaryDirectory() as config_home, tempfile.TemporaryDirectory() as cache_home:
            environment = {
                "XDG_CONFIG_HOME": config_home,
                "XDG_CACHE_HOME": cache_home,
                "AMENTUM_API_KEY": "",
            }
            with mock.patch.dict(os.environ, environment, clear=False):
                stdout = io.StringIO()
                stderr = io.StringIO()
                exit_code = run(
                    [
                        "ocean",
                        "gebco",
                        "--latitude",
                        "10",
                        "--longitude",
                        "20",
                    ],
                    out=stdout,
                    err=stderr,
                )

        self.assertEqual(exit_code, 2)
        self.assertIn("AMENTUM_API_KEY is set but empty.", stderr.getvalue())
