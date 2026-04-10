from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
from http import HTTPStatus
import sys
import time
from typing import Any, Iterable, TextIO

from amentum_cli.cache import CacheStore
from amentum_cli.config import cache_dir, config_path, load_config, resolve_api_key, save_config
from amentum_cli.http import ApiError, execute_operation
from amentum_cli.openapi import OperationSpec, ParameterSpec, load_operations
from amentum_cli.ranges import coerce_scalar, expand_parameter_grid, expand_range_values, parse_range_spec


class HelpFormatter(argparse.RawDescriptionHelpFormatter):
    pass


RANGE_ENABLED_SERVICES = {"atmosphere", "geomag", "gravity", "ocean"}
RANGE_ENABLED_PARAMETERS = {"latitude", "longitude"}
PROGRESS_FRAMES = ("[=     ]", "[==    ]", "[===   ]", "[ ==== ]", "[  ====]", "[   ===]", "[    ==]", "[     =]")


def _parameter_help(parameter: ParameterSpec) -> str:
    parts: list[str] = []
    parts.append("Required." if parameter.required else "Optional.")
    if parameter.description:
        parts.append(parameter.description)
    if parameter.enum_values:
        parts.append("Allowed: " + ", ".join(parameter.enum_values))
    if parameter.minimum is not None or parameter.maximum is not None:
        bounds = []
        if parameter.minimum is not None:
            bounds.append(f"min={parameter.minimum}")
        if parameter.maximum is not None:
            bounds.append(f"max={parameter.maximum}")
        parts.append(", ".join(bounds))
    if parameter.example is not None:
        parts.append(f"Example: {parameter.example}")
    return " | ".join(parts)


def _operation_description(operation: OperationSpec) -> str:
    if operation.service == "avrad":
        range_text = "Range sweeps: not supported for avrad operations."
    else:
        range_text = (
            "Range sweeps: repeat --range latitude:START:END:STEP and/or "
            "--range longitude:START:END:STEP to generate a coordinate grid."
        )
    lines = [
        f"{operation.method} {operation.endpoint_path}",
        "",
        operation.summary,
    ]
    if operation.description:
        lines.extend(["", operation.description])
    if operation.tag_text:
        lines.extend(["", operation.tag_text])
    lines.extend(
        [
            "",
            "Authentication: send your API key in the 'API-Key' request header.",
            range_text,
            (
                "Output: single requests print the raw API response. Multi-request "
                "runs include parameters, response, and from_cache fields."
            ),
        ]
    )
    return "\n".join(line for line in lines if line is not None)


def _range_help(operation: OperationSpec) -> str:
    if operation.service == "avrad":
        return "Range sweeps are not supported for avrad operations."
    return (
        "Latitude/longitude only. Use --range latitude:START:END:STEP and/or "
        "--range longitude:START:END:STEP. Repeatable; supplying both builds "
        "a latitude/longitude grid."
    )


def _supports_ranges(operation: OperationSpec) -> bool:
    return operation.service in RANGE_ENABLED_SERVICES


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="amentum",
        description="CLI for Amentum APIs generated from vendored OpenAPI specs.",
        formatter_class=HelpFormatter,
    )
    parser.set_defaults(handler=_handle_root)
    root_subparsers = parser.add_subparsers(dest="command")

    _build_config_commands(root_subparsers)
    _build_cache_commands(root_subparsers)
    _build_service_commands(root_subparsers)
    return parser


def _build_config_commands(root_subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    config_parser = root_subparsers.add_parser(
        "config",
        help="Manage CLI configuration",
        formatter_class=HelpFormatter,
    )
    config_subparsers = config_parser.add_subparsers(dest="config_command")

    set_key_parser = config_subparsers.add_parser("set-api-key", help="Store the shared API key")
    set_key_parser.add_argument("api_key", help="API key value")
    set_key_parser.set_defaults(handler=_handle_set_api_key)

    show_parser = config_subparsers.add_parser("show", help="Show active configuration")
    show_parser.set_defaults(handler=_handle_show_config)

    path_parser = config_subparsers.add_parser("path", help="Show configuration file path")
    path_parser.set_defaults(handler=_handle_config_path)


def _build_cache_commands(root_subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    cache_parser = root_subparsers.add_parser(
        "cache",
        help="Manage response cache",
        formatter_class=HelpFormatter,
    )
    cache_subparsers = cache_parser.add_subparsers(dest="cache_command")

    clear_parser = cache_subparsers.add_parser("clear", help="Delete all cached responses")
    clear_parser.set_defaults(handler=_handle_clear_cache)


def _build_service_commands(root_subparsers: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    services: dict[str, dict[tuple[str, ...], OperationSpec]] = {}
    for operation in load_operations():
        services.setdefault(operation.service, {})[operation.command_path] = operation

    for service, operation_map in sorted(services.items()):
        service_parser = root_subparsers.add_parser(
            service,
            help=f"{service} API operations",
            formatter_class=HelpFormatter,
        )
        service_subparsers = service_parser.add_subparsers(dest=f"{service}_command")
        tree: dict[str, Any] = {}
        for command_path, operation in operation_map.items():
            current = tree
            for segment in command_path[:-1]:
                current = current.setdefault(segment, {})
            current[command_path[-1]] = operation
        _add_operation_tree(service_subparsers, tree)


def _add_operation_tree(
    subparsers: argparse._SubParsersAction[argparse.ArgumentParser],
    tree: dict[str, Any],
) -> None:
    for segment, node in sorted(tree.items()):
        if isinstance(node, OperationSpec):
            operation_parser = subparsers.add_parser(
                segment,
                help=node.summary,
                description=_operation_description(node),
                formatter_class=HelpFormatter,
            )
            for parameter in node.parameters:
                option_name = f"--{parameter.name.replace('_', '-')}"
                operation_parser.add_argument(
                    option_name,
                    dest=parameter.dest,
                    help=_parameter_help(parameter),
                )
            if _supports_ranges(node):
                operation_parser.add_argument(
                    "--range",
                    action="append",
                    default=[],
                    metavar="PARAM:START:END:STEP",
                    help=_range_help(node),
                )
            operation_parser.add_argument(
                "--refresh",
                action="store_true",
                help="Bypass the local cache and fetch fresh responses.",
            )
            operation_parser.add_argument(
                "--timeout",
                type=float,
                default=60.0,
                help="HTTP timeout in seconds.",
            )
            operation_parser.add_argument(
                "--format",
                choices=("json", "jsonl"),
                default="json",
                help="Output format.",
            )
            operation_parser.set_defaults(handler=_handle_operation, operation=node)
            continue

        child_parser = subparsers.add_parser(
            segment,
            help=f"{segment} operations",
            formatter_class=HelpFormatter,
        )
        child_subparsers = child_parser.add_subparsers(dest=f"{segment}_command")
        _add_operation_tree(child_subparsers, node)


def _handle_root(_: argparse.Namespace, __: TextIO, err: TextIO) -> int:
    err.write("A command is required. Try 'amentum --help'.\n")
    return 2


def _handle_set_api_key(args: argparse.Namespace, out: TextIO, _: TextIO) -> int:
    config = load_config()
    config["api_key"] = args.api_key
    path = save_config(config)
    out.write(f"Saved API key to {path}\n")
    return 0


def _redact_config(config: dict[str, Any]) -> dict[str, Any]:
    redacted = dict(config)
    if redacted.get("api_key"):
        redacted["api_key"] = "***redacted***"
    return redacted


def _handle_show_config(_: argparse.Namespace, out: TextIO, __: TextIO) -> int:
    out.write(json.dumps(_redact_config(load_config()), indent=2, sort_keys=True))
    out.write("\n")
    return 0


def _handle_config_path(_: argparse.Namespace, out: TextIO, __: TextIO) -> int:
    out.write(f"{config_path()}\n")
    return 0


def _handle_clear_cache(_: argparse.Namespace, out: TextIO, __: TextIO) -> int:
    count = CacheStore(cache_dir()).clear()
    out.write(f"Deleted {count} cached response(s)\n")
    return 0


def _collect_fixed_params(args: argparse.Namespace, operation: OperationSpec) -> dict[str, Any]:
    params: dict[str, Any] = {}
    for parameter in operation.parameters:
        raw = getattr(args, parameter.dest, None)
        if raw is None:
            continue
        params[parameter.name] = coerce_scalar(raw, parameter.schema_type)
    return params


def _collect_range_values(args: argparse.Namespace, operation: OperationSpec) -> dict[str, list[Any]]:
    raw_ranges = getattr(args, "range", [])
    parameter_map = {parameter.name: parameter for parameter in operation.parameters}
    ranges: dict[str, list[Any]] = {}
    for raw in raw_ranges:
        request = parse_range_spec(raw)
        if request.name not in parameter_map:
            raise ValueError(f"Unknown parameter for range expansion: {request.name}")
        if request.name not in RANGE_ENABLED_PARAMETERS:
            allowed = ", ".join(sorted(RANGE_ENABLED_PARAMETERS))
            raise ValueError(
                f"Parameter '{request.name}' does not support range expansion. "
                f"Supported range parameters: {allowed}."
            )
        parameter = parameter_map[request.name]
        if not parameter.is_numeric:
            raise ValueError(f"Parameter '{request.name}' is not numeric.")
        ranges[request.name] = expand_range_values(request, parameter.schema_type)
    return ranges


def _validate_required_params(
    operation: OperationSpec,
    fixed_params: dict[str, Any],
    range_values: dict[str, list[Any]],
) -> None:
    missing = [
        parameter.name
        for parameter in operation.parameters
        if parameter.required
        and parameter.name not in fixed_params
        and parameter.name not in range_values
    ]
    if missing:
        raise ValueError("Missing required parameters: " + ", ".join(missing))


def _format_results(
    results: list[dict[str, Any]],
    output_format: str,
    out: TextIO,
) -> None:
    if output_format == "jsonl":
        for item in results:
            out.write(json.dumps(item, sort_keys=True))
            out.write("\n")
        return
    if len(results) == 1:
        out.write(json.dumps(results[0]["response"], indent=2, sort_keys=True))
        out.write("\n")
        return
    out.write(json.dumps(results, indent=2, sort_keys=True))
    out.write("\n")


def _extract_error_message(detail: Any) -> str:
    if isinstance(detail, dict):
        for key in ("error", "message", "detail"):
            value = detail.get(key)
            if value:
                return str(value)
        return json.dumps(detail, sort_keys=True)
    if isinstance(detail, list):
        return json.dumps(detail, sort_keys=True)
    return str(detail)


def _format_api_error(operation: OperationSpec, exc: ApiError) -> str:
    lines = ["Request failed"]
    lines.append(f"Service: {operation.service}")
    lines.append(f"Operation: {' '.join(operation.command_path)}")
    if exc.status_code is not None:
        try:
            status_text = HTTPStatus(exc.status_code).phrase
        except ValueError:
            status_text = "Unknown Status"
        lines.append(f"HTTP status: {exc.status_code} {status_text}")
    if exc.detail is not None:
        lines.append(f"Message: {_extract_error_message(exc.detail)}")
    else:
        lines.append(f"Message: {exc}")
    if exc.status_code in {401, 403}:
        lines.append("Hint: check your API key and confirm it is subscribed to this service.")
        lines.append("Hint: update the key with 'amentum config set-api-key <KEY>'.")
    return "\n".join(lines) + "\n"


class _ProgressReporter:
    def __init__(self, total: int, stream: TextIO) -> None:
        self.total = total
        self.stream = stream
        self._owned_stream: TextIO | None = None
        self.start = time.monotonic()
        if not bool(getattr(stream, "isatty", lambda: False)()):
            self._try_attach_tty()
        self.enabled = (
            bool(getattr(self.stream, "isatty", lambda: False)())
            and os.environ.get("TERM") != "dumb"
        )

    def _try_attach_tty(self) -> None:
        if os.name == "nt":
            return
        try:
            tty_stream = open("/dev/tty", "w", encoding="utf-8", buffering=1)
        except OSError:
            return
        if not tty_stream.isatty():
            tty_stream.close()
            return
        self.stream = tty_stream
        self._owned_stream = tty_stream

    def update(self, completed: int, cache_hits: int) -> None:
        if self.total <= 1 or not self.enabled:
            return
        width = 24
        filled = int((completed / self.total) * width)
        bar = "#" * filled + "-" * (width - filled)
        live_hits = completed - cache_hits
        elapsed = time.monotonic() - self.start
        frame = PROGRESS_FRAMES[completed % len(PROGRESS_FRAMES)]
        self.stream.write(
            f"\r\033[2K{frame} [{bar}] {completed}/{self.total} requests "
            f"cache={cache_hits} live={live_hits} elapsed={elapsed:0.1f}s"
        )
        self.stream.flush()

    def finish(self) -> None:
        if self.total <= 1 or not self.enabled:
            if self._owned_stream is not None:
                self._owned_stream.close()
                self._owned_stream = None
            return
        self.stream.write("\r\033[2K")
        self.stream.flush()
        if self._owned_stream is not None:
            self._owned_stream.close()
            self._owned_stream = None


def _execute_requests_concurrently(
    operation: OperationSpec,
    request_params: list[dict[str, Any]],
    api_key: str,
    cache_store: CacheStore,
    refresh: bool,
    timeout: float,
    err: TextIO,
) -> list[dict[str, Any]]:
    reporter = _ProgressReporter(len(request_params), err)
    reporter.update(0, 0)
    results: list[dict[str, Any] | None] = [None] * len(request_params)
    completed = 0
    cache_hits = 0
    max_workers = min(8, len(request_params))
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_map = {
            executor.submit(
                execute_operation,
                operation=operation,
                params=params,
                api_key=api_key,
                cache_store=cache_store,
                refresh=refresh,
                timeout=timeout,
            ): (index, params)
            for index, params in enumerate(request_params)
        }
        try:
            for future in as_completed(future_map):
                index, params = future_map[future]
                result = future.result()
                completed += 1
                if result["from_cache"]:
                    cache_hits += 1
                reporter.update(completed, cache_hits)
                results[index] = {
                    "from_cache": result["from_cache"],
                    "parameters": params,
                    "response": result["payload"],
                }
        except Exception:
            for future in future_map:
                future.cancel()
            reporter.finish()
            raise

    reporter.finish()
    return [item for item in results if item is not None]


def _handle_operation(args: argparse.Namespace, out: TextIO, err: TextIO) -> int:
    operation: OperationSpec = args.operation
    config = load_config()
    try:
        api_key = resolve_api_key(config)
    except ValueError as exc:
        err.write(f"{exc}\n")
        return 2
    if not api_key:
        err.write(
            "No API key configured. Run 'amentum config set-api-key <KEY>' "
            "or set AMENTUM_API_KEY.\n"
        )
        return 2

    try:
        fixed_params = _collect_fixed_params(args, operation)
        range_values = _collect_range_values(args, operation)
        _validate_required_params(operation, fixed_params, range_values)
    except ValueError as exc:
        err.write(f"{exc}\n")
        return 2

    request_params = expand_parameter_grid(fixed_params, range_values)
    cache_store = CacheStore(cache_dir())

    try:
        if len(request_params) == 1:
            params = request_params[0]
            result = execute_operation(
                operation=operation,
                params=params,
                api_key=api_key,
                cache_store=cache_store,
                refresh=args.refresh,
                timeout=args.timeout,
            )
            results = [
                {
                    "from_cache": result["from_cache"],
                    "parameters": params,
                    "response": result["payload"],
                }
            ]
        else:
            results = _execute_requests_concurrently(
                operation=operation,
                request_params=request_params,
                api_key=api_key,
                cache_store=cache_store,
                refresh=args.refresh,
                timeout=args.timeout,
                err=err,
            )
    except ApiError as exc:
        err.write(_format_api_error(operation, exc))
        return 1

    if any(item["from_cache"] for item in results):
        err.write("Used cached response data for at least one request.\n")
    _format_results(results, args.format, out)
    return 0


def run(argv: Iterable[str] | None = None, out: TextIO | None = None, err: TextIO | None = None) -> int:
    output = out or sys.stdout
    errors = err or sys.stderr
    parser = build_parser()
    try:
        args = parser.parse_args(list(argv) if argv is not None else None)
    except SystemExit as exc:
        return int(exc.code)
    handler = getattr(args, "handler", _handle_root)
    return handler(args, output, errors)
