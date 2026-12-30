"""Strict JSON input shared by CLI commands."""

import json
import math

from ._platform.platform_json_pairs import unique_object_pairs


def parse_json(text, description):
    """Reject ambiguous objects and non-JSON numeric constants at ingress."""

    def pairs(items):
        return unique_object_pairs(
            items,
            duplicate_error=lambda _key: ValueError(
                f"{description} contains duplicate JSON object keys"
            ),
        )

    def constant(_value):
        raise ValueError(f"{description} must contain finite JSON values")

    def finite_float(value):
        parsed = float(value)
        if not math.isfinite(parsed):
            raise ValueError(f"{description} must contain finite JSON values")
        return parsed

    try:
        parsed = json.loads(
            text,
            object_pairs_hook=pairs,
            parse_constant=constant,
            parse_float=finite_float,
        )
        pending = [(parsed, 0)]
        while pending:
            value, depth = pending.pop()
            if depth > 128:
                raise ValueError(f"{description} exceeds the JSON nesting limit")
            if isinstance(value, dict):
                pending.extend((child, depth + 1) for child in value.values())
            elif isinstance(value, list):
                pending.extend((child, depth + 1) for child in value)
        return parsed
    except json.JSONDecodeError as exc:
        raise ValueError(f"{description} must be valid JSON: {exc.msg}") from exc
    except RecursionError as exc:
        raise ValueError(f"{description} exceeds the JSON nesting limit") from exc
