"""Internal helpers for parsing VAPIX response bodies."""

from __future__ import annotations

import math
import re
from numbers import Real

from .exceptions import VapixResponseError

_ERROR_LINE = re.compile(r"^(?:#\s*)?error(?::|\s+-)", re.IGNORECASE)
_PRESET_HEADER = re.compile(
    r"^preset\s+positions\s+for\s+camera\s+(\d+)\s*$", re.IGNORECASE
)
_PRESET_PREFIX = "presetposno"


def is_error_body(text: str) -> str | None:
    """Return a VAPIX plain-text error line, if the body contains one."""
    for line in text.splitlines():
        stripped = line.lstrip()
        if _ERROR_LINE.match(stripped):
            return stripped.lstrip("#").lstrip()
    return None


def parse_key_value(text: str) -> dict[str, str]:
    """Parse a VAPIX ``key=value`` line response into a dict."""
    if message := is_error_body(text):
        raise VapixResponseError(message, body=text)

    values: dict[str, str] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, sep, value = line.partition("=")
        if sep:
            values[key.strip()] = value.strip()
    return values


def parse_preset_list(text: str, camera: int | None = None) -> dict[int, str]:
    """Parse preset names, optionally selecting one camera section."""
    if message := is_error_body(text):
        raise VapixResponseError(message, body=text)

    lines = text.splitlines()
    has_headers = any(_PRESET_HEADER.match(line.strip()) for line in lines)
    current_camera: int | None = None
    presets: dict[int, str] = {}

    for line in lines:
        stripped = line.strip()
        if header := _PRESET_HEADER.match(stripped):
            current_camera = int(header.group(1))
            continue

        key, separator, name = stripped.partition("=")
        if not separator or not key.lower().startswith(_PRESET_PREFIX):
            continue

        index_text = key[len(_PRESET_PREFIX) :].strip()
        try:
            index = int(index_text)
        except ValueError as exc:
            raise VapixResponseError(
                f"Invalid preset position index: {index_text!r}", body=text
            ) from exc
        if index <= 0:
            raise VapixResponseError(
                f"Invalid preset position index: {index_text!r}", body=text
            )

        if not has_headers or camera is None or current_camera == camera:
            presets[index] = name.strip()

    return presets


def parse_bool(value: str, *, field_name: str = "value") -> bool:
    """Parse the strict VAPIX boolean spellings ``true`` and ``false``."""
    normalized = value.strip().lower()
    if normalized == "true":
        return True
    if normalized == "false":
        return False
    raise VapixResponseError(f"Invalid {field_name} boolean value: {value!r}")


def validate_finite_float(
    value: float,
    label: str,
    *,
    minimum: float | None = None,
    maximum: float | None = None,
) -> float:
    """Validate and return a finite real number within optional bounds."""
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError(f"{label} must be a finite number")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{label} must be a finite number")
    if minimum is not None and result < minimum:
        raise ValueError(f"{label} must be at least {minimum}")
    if maximum is not None and result > maximum:
        raise ValueError(f"{label} must be at most {maximum}")
    return result


def validate_int_range(
    value: int,
    label: str,
    minimum: int,
    maximum: int | None = None,
) -> int:
    """Validate and return an integer within inclusive bounds."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{label} must be an integer")
    if value < minimum:
        raise ValueError(f"{label} must be at least {minimum}")
    if maximum is not None and value > maximum:
        raise ValueError(f"{label} must be at most {maximum}")
    return value


def format_wgs84_lat(value: float) -> str:
    """Format latitude as Axis fixed-width WGS-84 decimal degrees."""
    latitude = validate_finite_float(value, "latitude", minimum=-90, maximum=90)
    if latitude == 0:
        latitude = 0.0
    sign = "-" if latitude < 0 else ""
    return f"{sign}{abs(latitude):09.6f}"


def format_wgs84_lng(value: float) -> str:
    """Format longitude as Axis fixed-width WGS-84 decimal degrees."""
    longitude = validate_finite_float(value, "longitude", minimum=-180, maximum=180)
    if longitude == 0:
        longitude = 0.0
    sign = "-" if longitude < 0 else ""
    return f"{sign}{abs(longitude):010.6f}"
