from __future__ import annotations

import os
import tempfile
import unittest
from unittest import mock

from amentum_cli.config import config_path, load_config, resolve_api_key, save_config


class ConfigTests(unittest.TestCase):
    def test_save_and_load_config(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": temp_dir}, clear=False):
                save_config({"api_key": "secret"})
                self.assertEqual(load_config()["api_key"], "secret")
                self.assertTrue(str(config_path()).startswith(temp_dir))

    def test_environment_override_wins(self) -> None:
        with mock.patch.dict(os.environ, {"AMENTUM_API_KEY": "from-env"}, clear=False):
            self.assertEqual(resolve_api_key({"api_key": "from-config"}), "from-env")

    def test_empty_amentum_api_key_raises(self) -> None:
        with mock.patch.dict(os.environ, {"AMENTUM_API_KEY": ""}, clear=False):
            with self.assertRaisesRegex(ValueError, "AMENTUM_API_KEY is set but empty"):
                resolve_api_key({"api_key": "from-config"})
