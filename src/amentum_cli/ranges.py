from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any


def coerce_scalar(raw: str, schema_type: str | None) -> Any:
    if schema_type == "integer":
        return int(raw)
    if schema_type == "number":
        return float(raw)
    if schema_type == "boolean":
        lowered = raw.strip().lower()
        if lowered in {"true", "1", "yes", "on"}:
            return True
        if lowered in {"false", "0", "no", "off"}:
            return False
        raise ValueError(f"Invalid boolean value: {raw}")
    return raw


@dataclass(frozen=True)
class RangeRequest:
    name: str
    start: Decimal
    end: Decimal
    step: Decimal


def parse_range_spec(raw: str) -> RangeRequest:
    parts = raw.split(":")
    if len(parts) != 4:
        raise ValueError(
            f"Invalid range specification '{raw}'. Expected PARAM:START:END:STEP."
        )
    name, start, end, step = parts
    start_decimal = Decimal(start)
    end_decimal = Decimal(end)
    step_decimal = Decimal(step)
    if step_decimal == 0:
        raise ValueError("Range step must not be zero.")
    if end_decimal > start_decimal and step_decimal < 0:
        raise ValueError("Range step must be positive when end is greater than start.")
    if end_decimal < start_decimal and step_decimal > 0:
        raise ValueError("Range step must be negative when end is less than start.")
    return RangeRequest(
        name=name,
        start=start_decimal,
        end=end_decimal,
        step=step_decimal,
    )


def expand_range_values(request: RangeRequest, schema_type: str | None) -> list[Any]:
    values: list[Any] = []
    current = request.start
    if request.step > 0:
        compare = lambda left, right: left <= right
    else:
        compare = lambda left, right: left >= right
    while compare(current, request.end):
        if schema_type == "integer":
            values.append(int(current))
        elif schema_type == "number":
            values.append(float(current))
        else:
            raise ValueError(
                f"Parameter '{request.name}' does not support numeric ranges."
            )
        current += request.step
    return values


def expand_parameter_grid(
    fixed_params: dict[str, Any],
    range_values: dict[str, list[Any]],
) -> list[dict[str, Any]]:
    if not range_values:
        return [dict(fixed_params)]
    keys = list(range_values)
    expanded: list[dict[str, Any]] = []

    def visit(index: int, current: dict[str, Any]) -> None:
        if index >= len(keys):
            expanded.append(dict(current))
            return
        key = keys[index]
        for value in range_values[key]:
            current[key] = value
            visit(index + 1, current)
        current.pop(key, None)

    visit(0, dict(fixed_params))
    return expanded
