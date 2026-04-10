from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from importlib import resources
from pathlib import Path
from typing import Any

SERVICE_BASE_URLS = {
    "atmosphere": "https://atmosphere.amentum.io",
    "avrad": "https://avrad.amentum.io",
    "geomag": "https://geomag.amentum.io",
    "gravity": "https://gravity.amentum.io",
    "ocean": "https://ocean.amentum.io",
}


def _resource_root() -> Path:
    return Path(str(resources.files("amentum_cli").joinpath("specs")))


def _strip_html(text: str | None) -> str:
    if not text:
        return ""
    normalized = text.replace("<br>", "\n").replace("<br/>", "\n").replace("<br />", "\n")
    normalized = re.sub(r"</li>\s*", "\n", normalized, flags=re.IGNORECASE)
    normalized = re.sub(r"<li>\s*", "- ", normalized, flags=re.IGNORECASE)
    normalized = re.sub(r"<[^>]+>", "", normalized)
    normalized = normalized.replace("&nbsp;", " ").replace("&amp;", "&")
    normalized = re.sub(r"\n{3,}", "\n\n", normalized)
    return normalized.strip()


def _slugify(value: str) -> str:
    return value.strip("/").replace("_", "-")


@dataclass(frozen=True)
class ParameterSpec:
    name: str
    location: str
    required: bool
    schema_type: str | None
    description: str
    enum_values: tuple[str, ...]
    minimum: float | int | None
    maximum: float | int | None
    example: Any | None

    @property
    def is_numeric(self) -> bool:
        return self.schema_type in {"integer", "number"}

    @property
    def dest(self) -> str:
        return f"param_{self.name.replace('-', '_')}"


@dataclass(frozen=True)
class OperationSpec:
    service: str
    command_path: tuple[str, ...]
    method: str
    endpoint_path: str
    operation_id: str
    summary: str
    description: str
    parameters: tuple[ParameterSpec, ...]
    tag_text: str

    @property
    def url(self) -> str:
        return f"{SERVICE_BASE_URLS[self.service]}{self.endpoint_path}"


def _read_spec_documents() -> dict[str, dict[str, Any]]:
    spec_docs: dict[str, dict[str, Any]] = {}
    for path in _resource_root().glob("*.json"):
        service = path.name.split(".", 1)[0]
        with path.open("r", encoding="utf-8") as handle:
            spec_docs[service] = json.load(handle)
    return spec_docs


def _resolve_reference(document: dict[str, Any], value: Any) -> Any:
    if not isinstance(value, dict) or "$ref" not in value:
        return value
    ref = value["$ref"]
    if not ref.startswith("#/"):
        raise ValueError(f"Unsupported reference: {ref}")
    current: Any = document
    for part in ref[2:].split("/"):
        current = current[part]
    return current


def _build_parameter(document: dict[str, Any], raw: dict[str, Any]) -> ParameterSpec:
    resolved = _resolve_reference(document, raw)
    schema = _resolve_reference(document, resolved.get("schema", {}))
    enum_values = tuple(str(item) for item in schema.get("enum", []) or [])
    return ParameterSpec(
        name=resolved["name"],
        location=resolved.get("in", "query"),
        required=bool(resolved.get("required", False)),
        schema_type=schema.get("type"),
        description=_strip_html(resolved.get("description")),
        enum_values=enum_values,
        minimum=schema.get("minimum"),
        maximum=schema.get("maximum"),
        example=schema.get("example"),
    )


def _tag_lookup(document: dict[str, Any]) -> dict[str, str]:
    lookup: dict[str, str] = {}
    for tag in document.get("tags", []) or []:
        lookup[tag.get("name", "")] = _strip_html(tag.get("description"))
    return lookup


def _command_path_from_endpoint(endpoint_path: str) -> tuple[str, ...]:
    parts = [part for part in endpoint_path.split("/") if part]
    if not parts:
        return ("root",)
    return tuple(_slugify(part) for part in parts)


@lru_cache(maxsize=1)
def load_operations() -> tuple[OperationSpec, ...]:
    operations: list[OperationSpec] = []
    for service, document in sorted(_read_spec_documents().items()):
        tags = _tag_lookup(document)
        for endpoint_path, method_map in sorted(document.get("paths", {}).items()):
            for method, raw_operation in sorted(method_map.items()):
                if method.lower() not in {"get", "post", "put", "patch", "delete"}:
                    continue
                operation = _resolve_reference(document, raw_operation)
                parameters = tuple(
                    _build_parameter(document, item)
                    for item in operation.get("parameters", []) or []
                )
                operation_tags = operation.get("tags", []) or []
                tag_text = "\n\n".join(tags.get(tag, "") for tag in operation_tags if tags.get(tag))
                operations.append(
                    OperationSpec(
                        service=service,
                        command_path=_command_path_from_endpoint(endpoint_path),
                        method=method.upper(),
                        endpoint_path=endpoint_path,
                        operation_id=operation.get("operationId", endpoint_path),
                        summary=_strip_html(operation.get("summary")) or endpoint_path,
                        description=_strip_html(operation.get("description")),
                        parameters=parameters,
                        tag_text=tag_text,
                    )
                )
    return tuple(operations)


def find_operation(service: str, command_path: tuple[str, ...]) -> OperationSpec:
    for operation in load_operations():
        if operation.service == service and operation.command_path == command_path:
            return operation
    raise KeyError(f"Unknown operation: {service} {' '.join(command_path)}")
