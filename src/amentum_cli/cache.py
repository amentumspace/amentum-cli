from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


class CacheStore:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _canonical_payload(method: str, url: str, params: dict[str, Any]) -> bytes:
        payload = {
            "method": method.upper(),
            "url": url,
            "params": {key: params[key] for key in sorted(params)},
        }
        return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")

    def key_for(self, method: str, url: str, params: dict[str, Any]) -> str:
        return hashlib.sha256(self._canonical_payload(method, url, params)).hexdigest()

    def path_for(self, key: str) -> Path:
        return self.root / f"{key}.json"

    def get(self, key: str) -> dict[str, Any] | None:
        path = self.path_for(key)
        if not path.exists():
            return None
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle)

    def set(self, key: str, value: dict[str, Any]) -> Path:
        path = self.path_for(key)
        with path.open("w", encoding="utf-8") as handle:
            json.dump(value, handle, indent=2, sort_keys=True)
            handle.write("\n")
        return path

    def clear(self) -> int:
        count = 0
        for path in self.root.glob("*.json"):
            path.unlink()
            count += 1
        return count
