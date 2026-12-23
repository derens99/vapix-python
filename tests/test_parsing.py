from __future__ import annotations

import math

import pytest

from vapix_python._parsing import (
    format_wgs84_lat,
    format_wgs84_lng,
    is_error_body,
    parse_bool,
    parse_key_value,
    parse_preset_list,
    validate_finite_float,
    validate_int_range,
)
from vapix_python.exceptions import VapixResponseError


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ("# Error: bad request", "Error: bad request"),
        ("  #Error: bad request", "Error: bad request"),
        ("ERROR: bad request", "ERROR: bad request"),
        ("\n  Error - bad request", "Error - bad request"),
        ("root.Brand.ErrorMessage=none", None),
        ("# ordinary comment", None),
    ],
)
def test_is_error_body(body, expected):
    assert is_error_body(body) == expected


def test_parse_key_value_strips_and_skips_comments():
    assert parse_key_value("\n# comment\n key = first=second \ninvalid\n") == {
        "key": "first=second"
    }


def test_parse_key_value_raises_for_error_body():
    body = "# Error: invalid group"
    with pytest.raises(VapixResponseError, match="invalid group") as raised:
        parse_key_value(body)
    assert raised.value.body == body


def test_parse_key_value_does_not_confuse_error_parameter():
    assert parse_key_value("root.Brand.ErrorMessage=none") == {"root.Brand.ErrorMessage": "none"}


def test_parse_preset_list_selects_camera_section():
    body = """Preset Positions for camera 1
presetposno1=Entrance
presetposno2=Loading Dock
Preset Positions for Camera 2
presetposno1=Lobby
"""
    assert parse_preset_list(body, camera=1) == {1: "Entrance", 2: "Loading Dock"}
    assert parse_preset_list(body, camera=2) == {1: "Lobby"}


def test_parse_preset_list_includes_all_sections_without_camera():
    body = """Preset Positions for camera 1
presetposno1=Entrance
Preset Positions for camera 2
presetposno2=Lobby
"""
    assert parse_preset_list(body) == {1: "Entrance", 2: "Lobby"}


def test_parse_preset_list_without_headers_includes_entries():
    assert parse_preset_list("presetposno1=One\nPRESETPOSNO2=Two", camera=3) == {
        1: "One",
        2: "Two",
    }


@pytest.mark.parametrize("index", ["zero", "0", "-1", ""])
def test_parse_preset_list_rejects_invalid_index(index):
    with pytest.raises(VapixResponseError, match="Invalid preset"):
        parse_preset_list(f"presetposno{index}=Bad")


def test_parse_preset_list_raises_for_error_body():
    with pytest.raises(VapixResponseError):
        parse_preset_list("# Error: presets unavailable")


@pytest.mark.parametrize(("value", "expected"), [(" true ", True), ("FALSE", False)])
def test_parse_bool_accepts_only_strict_boolean_words(value, expected):
    assert parse_bool(value) is expected


@pytest.mark.parametrize("value", ["yes", "1", "", "truth"])
def test_parse_bool_rejects_other_values(value):
    with pytest.raises(VapixResponseError, match=rf"enabled.*{value!r}"):
        parse_bool(value, field_name="enabled")


def test_validate_finite_float_returns_float_and_checks_bounds():
    assert validate_finite_float(2, "level", minimum=1, maximum=3) == 2.0
    assert isinstance(validate_finite_float(2, "level"), float)
    with pytest.raises(ValueError, match="level"):
        validate_finite_float(0, "level", minimum=1)
    with pytest.raises(ValueError, match="level"):
        validate_finite_float(4, "level", maximum=3)


@pytest.mark.parametrize("value", [True, "1", math.nan, math.inf, -math.inf])
def test_validate_finite_float_rejects_non_finite_or_non_real(value):
    with pytest.raises(ValueError, match="coordinate"):
        validate_finite_float(value, "coordinate")


def test_validate_int_range_returns_int_and_checks_bounds():
    assert validate_int_range(2, "camera", 1, 3) == 2
    with pytest.raises(ValueError, match="camera"):
        validate_int_range(0, "camera", 1)
    with pytest.raises(ValueError, match="camera"):
        validate_int_range(4, "camera", 1, 3)


@pytest.mark.parametrize("value", [True, 1.0, "1"])
def test_validate_int_range_rejects_bool_and_non_int(value):
    with pytest.raises(ValueError, match="camera"):
        validate_int_range(value, "camera", 1)


@pytest.mark.parametrize(
    ("value", "expected"),
    [(1.5, "01.500000"), (-4.25, "-04.250000"), (59.3293, "59.329300")],
)
def test_format_wgs84_lat(value, expected):
    assert format_wgs84_lat(value) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [(2.0, "002.000000"), (13.220431, "013.220431"), (-71.0589, "-071.058900")],
)
def test_format_wgs84_lng(value, expected):
    assert format_wgs84_lng(value) == expected


def test_wgs84_formatters_clean_negative_zero():
    assert format_wgs84_lat(-0.0) == "00.000000"
    assert format_wgs84_lng(-0.0) == "000.000000"


@pytest.mark.parametrize(
    ("formatter", "value"),
    [
        (format_wgs84_lat, -90.1),
        (format_wgs84_lat, 90.1),
        (format_wgs84_lng, -180.1),
        (format_wgs84_lng, 180.1),
        (format_wgs84_lat, math.nan),
        (format_wgs84_lng, math.inf),
        (format_wgs84_lat, True),
    ],
)
def test_wgs84_formatters_reject_invalid_values(formatter, value):
    with pytest.raises(ValueError, match=r"latitude|longitude"):
        formatter(value)
