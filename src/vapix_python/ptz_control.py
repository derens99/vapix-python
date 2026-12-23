"""Pan/tilt/zoom control through the Axis VAPIX PTZ CGI endpoints."""

from __future__ import annotations

import time
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from ._parsing import (
    is_error_body,
    parse_key_value,
    parse_preset_list,
    validate_finite_float,
    validate_int_range,
)
from .exceptions import VapixResponseError

if TYPE_CHECKING:
    from .vapix_api import VapixAPI

_PTZ_ENDPOINT = "com/ptz.cgi"
_PTZ_CONFIG_ENDPOINT = "com/ptzconfig.cgi"


@dataclass(frozen=True)
class PTZPosition:
    """Position and imaging state returned by a VAPIX position query."""

    pan: float
    tilt: float
    zoom: float
    autofocus: bool | None = None
    autoiris: bool | None = None
    focus: int | None = None
    iris: int | None = None
    brightness: int | None = None
    raw: dict[str, str] = field(default_factory=dict, repr=False)


class PTZControl:
    """Control an Axis camera's pan, tilt, zoom, presets, and optics."""

    def __init__(self, api: VapixAPI) -> None:
        self.api = api

    def _command(
        self,
        params: Mapping[str, Any],
        *,
        endpoint: str = _PTZ_ENDPOINT,
    ) -> str:
        """Send a command with the common PTZ CGI arguments."""
        payload: dict[str, Any] = {
            "camera": self.api.camera,
            "html": "no",
            "timestamp": int(time.time()),
        }
        payload.update(params)
        response = self.api._request_text(endpoint, method="GET", params=payload)
        if error := is_error_body(response):
            raise VapixResponseError(
                f"PTZ command rejected by camera: {error}", body=response
            )
        return response

    @staticmethod
    def _with_camera(
        params: Mapping[str, Any], camera: int | None
    ) -> dict[str, Any]:
        payload = dict(params)
        if camera is not None:
            payload["camera"] = validate_int_range(camera, "camera", 1)
        return payload

    @staticmethod
    def _speed(speed: int | None) -> dict[str, int]:
        if speed is None:
            return {}
        return {"speed": validate_int_range(speed, "speed", 1, 100)}

    @staticmethod
    def _name(name: str, label: str = "preset name") -> str:
        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"{label} must be a non-empty string")
        return name

    def _live_command(
        self, params: Mapping[str, Any], camera: int | None = None
    ) -> str:
        return self._command(self._with_camera(params, camera))

    def _config_command(
        self, params: Mapping[str, Any], camera: int | None = None
    ) -> str:
        return self._command(
            self._with_camera(params, camera), endpoint=_PTZ_CONFIG_ENDPOINT
        )

    # Queries
    def get_position(self, *, camera: int | None = None) -> PTZPosition:
        """Return the camera's current position and available imaging state."""
        response = self._live_command({"query": "position"}, camera)
        values = parse_key_value(response)

        try:
            pan = validate_finite_float(float(values["pan"]), "pan")
            tilt = validate_finite_float(float(values["tilt"]), "tilt")
            zoom = validate_finite_float(float(values["zoom"]), "zoom")
        except (KeyError, ValueError) as exc:
            raise VapixResponseError(
                f"Could not parse PTZ position from response: {response!r}",
                body=response,
            ) from exc

        def optional_switch(key: str) -> bool | None:
            if key not in values:
                return None
            normalized = values[key].strip().lower()
            if normalized == "on":
                return True
            if normalized == "off":
                return False
            raise VapixResponseError(
                f"Invalid PTZ {key} value: {values[key]!r}", body=response
            )

        def optional_integer(key: str) -> int | None:
            if key not in values:
                return None
            try:
                return int(values[key])
            except ValueError as exc:
                raise VapixResponseError(
                    f"Invalid PTZ {key} value: {values[key]!r}", body=response
                ) from exc

        return PTZPosition(
            pan=pan,
            tilt=tilt,
            zoom=zoom,
            autofocus=optional_switch("autofocus"),
            autoiris=optional_switch("autoiris"),
            focus=optional_integer("focus"),
            iris=optional_integer("iris"),
            brightness=optional_integer("brightness"),
            raw=values,
        )

    def get_limits(self, *, camera: int | None = None) -> dict[str, str]:
        """Return the raw PTZ limit fields reported by the camera."""
        return parse_key_value(self._live_command({"query": "limits"}, camera))

    def get_presets(self, *, camera: int | None = None) -> dict[int, str]:
        """Return server presets for the selected camera."""
        resolved_camera = self.api.camera
        if camera is not None:
            resolved_camera = validate_int_range(camera, "camera", 1)
        response = self._live_command(
            {"query": "presetposall", "camera": resolved_camera}
        )
        return parse_preset_list(response, camera=resolved_camera)

    def get_speed(self, *, camera: int | None = None) -> int:
        """Return the current movement speed."""
        response = self._live_command({"query": "speed"}, camera)
        values = parse_key_value(response)
        raw_speed = values.get("speed", response.strip())
        try:
            return int(raw_speed)
        except ValueError as exc:
            raise VapixResponseError(
                f"Could not parse PTZ speed from response: {response!r}",
                body=response,
            ) from exc

    def get_capabilities(self, *, camera: int | None = None) -> str:
        """Return the camera's raw PTZ capability description."""
        return self._live_command({"info": 1}, camera)

    # Movement
    def absolute_move(
        self,
        pan: float | None = None,
        tilt: float | None = None,
        zoom: float | None = None,
        *,
        speed: int | None = None,
        camera: int | None = None,
    ) -> None:
        """Move one or more axes to absolute positions."""
        if pan is None and tilt is None and zoom is None:
            raise ValueError("absolute_move requires pan, tilt, or zoom")
        params: dict[str, Any] = self._speed(speed)
        if pan is not None:
            params["pan"] = validate_finite_float(pan, "pan")
        if tilt is not None:
            params["tilt"] = validate_finite_float(tilt, "tilt")
        if zoom is not None:
            params["zoom"] = validate_finite_float(zoom, "zoom")
        self._live_command(params, camera)

    def relative_move(
        self,
        pan: float | None = None,
        tilt: float | None = None,
        zoom: float | None = None,
        *,
        speed: int | None = None,
        camera: int | None = None,
    ) -> None:
        """Move one or more axes by relative offsets."""
        if pan is None and tilt is None and zoom is None:
            raise ValueError("relative_move requires pan, tilt, or zoom")
        params: dict[str, Any] = self._speed(speed)
        if pan is not None:
            params["rpan"] = validate_finite_float(pan, "pan")
        if tilt is not None:
            params["rtilt"] = validate_finite_float(tilt, "tilt")
        if zoom is not None:
            params["rzoom"] = validate_finite_float(zoom, "zoom")
        self._live_command(params, camera)

    def continuous_move(
        self,
        pan: int = 0,
        tilt: int = 0,
        zoom: int = 0,
        *,
        camera: int | None = None,
    ) -> None:
        """Start continuous pan, tilt, and zoom movement."""
        pan = validate_int_range(pan, "pan", -100, 100)
        tilt = validate_int_range(tilt, "tilt", -100, 100)
        zoom = validate_int_range(zoom, "zoom", -100, 100)
        self._live_command(
            {
                "continuouspantiltmove": f"{pan},{tilt}",
                "continuouszoommove": zoom,
            },
            camera,
        )

    def continuous_pantilt(
        self, pan: int, tilt: int, *, camera: int | None = None
    ) -> None:
        """Start continuous pan and tilt movement."""
        pan = validate_int_range(pan, "pan", -100, 100)
        tilt = validate_int_range(tilt, "tilt", -100, 100)
        self._live_command({"continuouspantiltmove": f"{pan},{tilt}"}, camera)

    def continuous_zoom(self, zoom: int, *, camera: int | None = None) -> None:
        """Start continuous zoom movement."""
        zoom = validate_int_range(zoom, "zoom", -100, 100)
        self._live_command({"continuouszoommove": zoom}, camera)

    def continuous_focus(self, focus: int, *, camera: int | None = None) -> None:
        """Start continuous focus movement."""
        focus = validate_int_range(focus, "focus", -100, 100)
        self._live_command({"continuousfocusmove": focus}, camera)

    def continuous_iris(self, iris: int, *, camera: int | None = None) -> None:
        """Start continuous iris movement."""
        iris = validate_int_range(iris, "iris", -100, 100)
        self._live_command({"continuousirismove": iris}, camera)

    def continuous_brightness(
        self, brightness: int, *, camera: int | None = None
    ) -> None:
        """Start continuous brightness adjustment."""
        brightness = validate_int_range(brightness, "brightness", -100, 100)
        self._live_command({"continuousbrightnessmove": brightness}, camera)

    def stop(self, *, camera: int | None = None) -> None:
        """Stop continuous pan, tilt, and zoom movement."""
        self._live_command(
            {"continuouspantiltmove": "0,0", "continuouszoommove": 0}, camera
        )

    def center_move(
        self,
        x: int,
        y: int,
        *,
        speed: int | None = None,
        camera: int | None = None,
    ) -> None:
        """Center the view on image coordinates."""
        self._live_command({"center": f"{x},{y}", **self._speed(speed)}, camera)

    def area_zoom(
        self,
        x: int,
        y: int,
        zoom: int,
        *,
        speed: int | None = None,
        camera: int | None = None,
    ) -> None:
        """Center on image coordinates and zoom by a relative factor."""
        self._live_command(
            {"areazoom": f"{x},{y},{zoom}", **self._speed(speed)}, camera
        )

    def move(
        self,
        direction: str,
        *,
        speed: int | None = None,
        camera: int | None = None,
    ) -> None:
        """Move in a named direction."""
        direction = self._name(direction, "direction")
        self._live_command({"move": direction, **self._speed(speed)}, camera)

    def go_home(
        self, *, speed: int | None = None, camera: int | None = None
    ) -> None:
        """Recall the home position."""
        self._live_command({"move": "home", **self._speed(speed)}, camera)

    def set_speed(self, speed: int, *, camera: int | None = None) -> None:
        """Set the movement speed used by subsequent commands."""
        speed = validate_int_range(speed, "speed", 1, 100)
        self._live_command({"speed": speed}, camera)

    # Preset recall
    def goto_preset_name(
        self,
        name: str,
        *,
        speed: int | None = None,
        camera: int | None = None,
    ) -> None:
        """Recall a server preset by name."""
        name = self._name(name)
        self._live_command(
            {"gotoserverpresetname": name, **self._speed(speed)}, camera
        )

    def goto_preset_no(
        self,
        number: int,
        *,
        speed: int | None = None,
        camera: int | None = None,
    ) -> None:
        """Recall a server preset by number."""
        number = validate_int_range(number, "preset_number", 1)
        self._live_command(
            {"gotoserverpresetno": number, **self._speed(speed)}, camera
        )

    def goto_device_preset(
        self,
        number: int,
        *,
        speed: int | None = None,
        camera: int | None = None,
    ) -> None:
        """Recall a device-specific preset."""
        number = validate_int_range(number, "preset_number", 1)
        self._live_command(
            {"gotodevicepreset": number, **self._speed(speed)}, camera
        )

    # Optical and imaging controls
    def _set_level(
        self, parameter: str, level: int, camera: int | None = None
    ) -> None:
        level = validate_int_range(level, parameter, 0, 9999)
        self._live_command({parameter: level}, camera)

    def set_iris(self, level: int, *, camera: int | None = None) -> None:
        """Set the absolute iris level."""
        self._set_level("iris", level, camera)

    def set_focus(self, level: int, *, camera: int | None = None) -> None:
        """Set the absolute focus level."""
        self._set_level("focus", level, camera)

    def set_zoom(self, level: int, *, camera: int | None = None) -> None:
        """Set the absolute zoom level."""
        self._set_level("zoom", level, camera)

    def set_brightness(self, level: int, *, camera: int | None = None) -> None:
        """Set the absolute brightness level."""
        self._set_level("brightness", level, camera)

    def set_autofocus(
        self, enabled: bool = True, *, camera: int | None = None
    ) -> None:
        """Enable or disable autofocus."""
        self._live_command({"autofocus": "on" if enabled else "off"}, camera)

    def set_autoiris(
        self, enabled: bool = True, *, camera: int | None = None
    ) -> None:
        """Enable or disable automatic iris control."""
        self._live_command({"autoiris": "on" if enabled else "off"}, camera)

    # Preset and home configuration
    def set_preset_name(
        self,
        name: str,
        *,
        home: bool = False,
        camera: int | None = None,
    ) -> None:
        """Store the current position as a named server preset."""
        params: dict[str, Any] = {"setserverpresetname": self._name(name)}
        if home:
            params["home"] = "yes"
        self._config_command(params, camera)

    def set_preset_no(
        self,
        number: int,
        *,
        home: bool = False,
        camera: int | None = None,
    ) -> None:
        """Store the current position as a numbered server preset."""
        number = validate_int_range(number, "preset_number", 1)
        params: dict[str, Any] = {"setserverpresetno": number}
        if home:
            params["home"] = "yes"
        self._config_command(params, camera)

    def rename_preset_no(
        self, number: int, new_name: str, *, camera: int | None = None
    ) -> None:
        """Rename a numbered server preset."""
        number = validate_int_range(number, "preset_number", 1)
        self._config_command(
            {"renameserverpresetno": number, "newname": self._name(new_name)},
            camera,
        )

    def remove_preset_name(
        self, name: str, *, camera: int | None = None
    ) -> None:
        """Remove a server preset by name."""
        self._config_command({"removeserverpresetname": self._name(name)}, camera)

    def remove_preset_no(
        self, number: int, *, camera: int | None = None
    ) -> None:
        """Remove a server preset by number."""
        number = validate_int_range(number, "preset_number", 1)
        self._config_command({"removeserverpresetno": number}, camera)

    def set_device_preset(
        self, number: int, *, camera: int | None = None
    ) -> None:
        """Store the current position as a device-specific preset."""
        number = validate_int_range(number, "preset_number", 1)
        self._config_command({"setdevicepreset": number}, camera)

    def set_home(
        self,
        *,
        preset_name: str | None = None,
        preset_number: int | None = None,
        camera: int | None = None,
    ) -> None:
        """Set the current or selected server preset as home."""
        if preset_name is not None and preset_number is not None:
            raise ValueError("preset_name and preset_number are mutually exclusive")

        params: dict[str, Any] = {"home": "yes"}
        if preset_name is not None:
            params["setserverpresetname"] = self._name(preset_name)
        if preset_number is not None:
            params["setserverpresetno"] = validate_int_range(
                preset_number, "preset_number", 1
            )
        self._config_command(params, camera)
