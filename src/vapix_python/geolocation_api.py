"""Geolocation (position/heading) support via the VAPIX geolocation API."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import TYPE_CHECKING

from ._parsing import (
    format_wgs84_lat,
    format_wgs84_lng,
    is_error_body,
    parse_bool,
    validate_finite_float,
)
from .exceptions import VapixResponseError

if TYPE_CHECKING:  # imported for type hints only, avoids a circular import
    from .vapix_api import VapixAPI


@dataclass(frozen=True)
class GeoPosition:
    """The camera's configured geographic position and heading."""

    lat: float
    lon: float
    heading: float | None
    valid_position: bool
    valid_heading: bool
    text: str = ""
    std_dev_position: float | None = None
    std_dev_heading: float | None = None


def _local_name(tag: str) -> str:
    """Return an XML tag without its namespace."""
    return tag.rsplit("}", 1)[-1]


def _find_child(elem: ET.Element, name: str) -> ET.Element | None:
    """Find a direct child by local tag name."""
    return next((child for child in elem if _local_name(child.tag) == name), None)


def _find_descendant(elem: ET.Element, name: str) -> ET.Element | None:
    """Find an element at any depth by local tag name, including *elem*."""
    return next((child for child in elem.iter() if _local_name(child.tag) == name), None)


_FORBIDDEN_XML_DECLARATIONS = ("<!doctype", "<!entity")


def _parse_xml(text: str) -> ET.Element:
    lowered = text.lower()
    if any(token in lowered for token in _FORBIDDEN_XML_DECLARATIONS):
        raise VapixResponseError(
            "Geolocation XML contains forbidden DTD or entity declaration",
            body=text,
        )
    try:
        return ET.fromstring(text)  # noqa: S314 - DTD/entity declarations rejected above
    except ET.ParseError as exc:
        raise VapixResponseError("Camera returned invalid geolocation XML", body=text) from exc


def _raise_on_error(root: ET.Element, raw: str) -> None:
    """Raise when a VAPIX geolocation response contains an error element."""
    error = _find_child(root, "Error")
    if error is None:
        error = _find_descendant(root, "Error")
    if error is None:
        return

    code_element = _find_child(error, "ErrorCode")
    description_element = _find_child(error, "ErrorDescription")
    code = (code_element.text or "").strip() if code_element is not None else None
    description = (
        (description_element.text or "").strip()
        if description_element is not None
        else "unknown error"
    )
    raise VapixResponseError(
        f"Geolocation request failed: {description}",
        error_code=code,
        body=raw,
    )


def _element_text(parent: ET.Element, name: str) -> str | None:
    element = _find_child(parent, name)
    if element is None or element.text is None:
        return None
    value = element.text.strip()
    return value or None


def _required_float(parent: ET.Element, name: str, raw: str) -> float:
    value = _element_text(parent, name)
    if value is None:
        raise VapixResponseError(f"Geolocation response is missing {name}", body=raw)
    try:
        return float(value)
    except ValueError as exc:
        raise VapixResponseError(
            f"Geolocation response contains invalid {name}: {value!r}", body=raw
        ) from exc


def _optional_float(parent: ET.Element, name: str, raw: str) -> float | None:
    value = _element_text(parent, name)
    if value is None:
        return None
    try:
        return float(value)
    except ValueError as exc:
        raise VapixResponseError(
            f"Geolocation response contains invalid {name}: {value!r}", body=raw
        ) from exc


def _boolean(parent: ET.Element, name: str, raw: str) -> bool:
    value = _element_text(parent, name)
    if value is None:
        return False
    try:
        return parse_bool(value, field_name=name)
    except VapixResponseError as exc:
        raise VapixResponseError(str(exc), body=raw) from exc


class GeolocationAPI:
    """Read and update the camera's configured geolocation."""

    def __init__(self, api: VapixAPI) -> None:
        self.api = api

    def get_position(self) -> GeoPosition:
        """Return the camera's configured location and heading."""
        response = self.api._request_text("geolocation/get.cgi")
        root = _parse_xml(response)
        _raise_on_error(root, response)

        get_success = _find_descendant(root, "GetSuccess")
        if get_success is not None:
            location = _find_child(get_success, "Location")
            coords = location if location is not None else get_success
            meta_fallback = get_success
        else:
            location = _find_descendant(root, "Location")
            coords = location if location is not None else root
            meta_fallback = root

        def meta_parent(name: str) -> ET.Element:
            return coords if _find_child(coords, name) is not None else meta_fallback

        text_element = _find_child(meta_parent("Text"), "Text")
        text = "" if text_element is None or text_element.text is None else text_element.text

        return GeoPosition(
            lat=_required_float(coords, "Lat", response),
            lon=_required_float(coords, "Lng", response),
            heading=_optional_float(coords, "Heading", response),
            valid_position=_boolean(meta_parent("ValidPosition"), "ValidPosition", response),
            valid_heading=_boolean(meta_parent("ValidHeading"), "ValidHeading", response),
            text=text,
            std_dev_position=_optional_float(
                meta_parent("StandardDevPosition"), "StandardDevPosition", response
            ),
            std_dev_heading=_optional_float(
                meta_parent("StandardDevHeading"), "StandardDevHeading", response
            ),
        )

    def set_position(
        self,
        *,
        lat: float | None = None,
        lon: float | None = None,
        heading: float | None = None,
        text: str | None = None,
    ) -> None:
        """Update one or more configured geolocation fields."""
        if lat is None and lon is None and heading is None and text is None:
            raise ValueError("at least one geolocation field must be provided")

        params: dict[str, str | float] = {}
        if lat is not None:
            params["lat"] = format_wgs84_lat(lat)
        if lon is not None:
            params["lng"] = format_wgs84_lng(lon)
        if heading is not None:
            validate_finite_float(heading, "heading", minimum=0, maximum=360)
            params["heading"] = heading
        if text is not None:
            params["text"] = text

        response = self.api._request_text("geolocation/set.cgi", method="POST", params=params)
        if response.lstrip().startswith("<"):
            root = _parse_xml(response)
            _raise_on_error(root, response)
        elif error := is_error_body(response):
            raise VapixResponseError(error, body=response)
