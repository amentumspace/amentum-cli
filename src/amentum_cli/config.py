from __future__ import annotations

import json
import os
import sys
from pathlib import Path

APP_DIR_NAME = "amentum-cli"
CONFIG_FILE_NAME = "config.json"


def config_dir() -> Path:
    xdg_root = os.environ.get("XDG_CONFIG_HOME")
    if xdg_root:
        root = Path(xdg_root)
    elif sys.platform == "win32":
        root = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    elif sys.platform == "darwin":
        root = Path.home() / "Library" / "Application Support"
    else:
        root = Path.home() / ".config"
    return root / APP_DIR_NAME


def cache_dir() -> Path:
    xdg_root = os.environ.get("XDG_CACHE_HOME")
    if xdg_root:
        root = Path(xdg_root)
    elif sys.platform == "win32":
        root = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    elif sys.platform == "darwin":
        root = Path.home() / "Library" / "Caches"
    else:
        root = Path.home() / ".cache"
    return root / APP_DIR_NAME


def config_path() -> Path:
    return config_dir() / CONFIG_FILE_NAME


def default_config() -> dict[str, object]:
    return {"api_key": None}


def load_config() -> dict[str, object]:
    path = config_path()
    if not path.exists():
        return default_config()
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    merged = default_config()
    merged.update(data)
    return merged


def save_config(config: dict[str, object]) -> Path:
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(config, handle, indent=2, sort_keys=True)
        handle.write("\n")
    return path


def resolve_api_key(config: dict[str, object] | None = None) -> str | None:
    if "AMENTUM_API_KEY" in os.environ:
        env_key = os.environ["AMENTUM_API_KEY"]
        if env_key == "":
            raise ValueError("AMENTUM_API_KEY is set but empty.")
        return env_key
    env_key = os.environ.get("API_KEY")
    if env_key:
        return env_key
    active_config = config if config is not None else load_config()
    api_key = active_config.get("api_key")
    return str(api_key) if api_key else None
