from __future__ import annotations

import io
import json
import os
import tempfile
import unittest
from unittest import mock

from amentum_cli.cli import build_parser, run


class CliTests(unittest.TestCase):
    def test_help_uses_openapi_content(self) -> None:
        parser = build_parser()
        help_text = parser.format_help()
        self.assertIn("ocean", help_text)
        self.assertIn("gravity", help_text)

    def test_config_command_writes_api_key(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": temp_dir}, clear=False):
                stdout = io.StringIO()
                stderr = io.StringIO()
                exit_code = run(["config", "set-api-key", "abc123"], out=stdout, err=stderr)
                self.assertEqual(exit_code, 0)
                self.assertIn("Saved API key", stdout.getvalue())

    def test_generated_operation_executes_request(self) -> None:
        with tempfile.TemporaryDirectory() as config_home, tempfile.TemporaryDirectory() as cache_home:
            environment = {
                "XDG_CONFIG_HOME": config_home,
                "XDG_CACHE_HOME": cache_home,
                "AMENTUM_API_KEY": "abc123",
            }
            with mock.patch.dict(os.environ, environment, clear=False):
                mocked_result = {"ok": True}
                with mock.patch("amentum_cli.cli.execute_operation") as execute_operation:
                    execute_operation.return_value = {"from_cache": False, "payload": mocked_result}
                    stdout = io.StringIO()
                    stderr = io.StringIO()
                    exit_code = run(
                        [
                            "gravity",
                            "egm2008",
                            "geoid-height",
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

    def test_range_expansion_generates_multiple_requests(self) -> None:
        with tempfile.TemporaryDirectory() as config_home, tempfile.TemporaryDirectory() as cache_home:
            environment = {
                "XDG_CONFIG_HOME": config_home,
                "XDG_CACHE_HOME": cache_home,
                "AMENTUM_API_KEY": "abc123",
            }
            with mock.patch.dict(os.environ, environment, clear=False):
                with mock.patch("amentum_cli.cli.execute_operation") as execute_operation:
                    execute_operation.return_value = {"from_cache": False, "payload": {"ok": True}}
                    stdout = io.StringIO()
                    exit_code = run(
                        [
                            "geomag",
                            "wmmhr",
                            "--longitude",
                            "20",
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
                        ],
                        out=stdout,
                        err=io.StringIO(),
                    )
                self.assertEqual(exit_code, 0)
                self.assertEqual(execute_operation.call_count, 3)
