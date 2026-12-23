"""Core client for the Axis VAPIX HTTP API."""

from __future__ import annotations

import logging
import math
import re
import time
from collections.abc import Mapping
from numbers import Real
from types import TracebackType
from typing import Any

import requests
from requests.auth import HTTPBasicAuth, HTTPDigestAuth

from ._parsing import is_error_body, parse_key_value, validate_int_range
from .exceptions import (
    VapixAuthenticationError,
    VapixPermissionError,
    VapixRequestError,
    VapixResponseError,
)
from .geolocation_api import GeolocationAPI
from .ptz_control import PTZControl

_SUPPORTED_METHODS = frozenset({"GET", "POST"})
logger = logging.getLogger(__name__)


class VapixAPI:
    """Client for interacting with Axis cameras through the VAPIX API.

    The client owns a single authenticated :class:`requests.Session` and exposes
    feature areas as attributes (``ptz``, ``geolocation``). It can be used as a
    context manager so the underlying session is always closed::

        with VapixAPI("192.168.0.90", "root", "secret") as api:
            pan, tilt, zoom = api.ptz.get_current_position()

    Args:
        host: IP address or hostname of the camera.
        user: Username for API authentication.
        password: Password for API authentication.
        timeout: Timeout in seconds applied to every HTTP request.
        secure: Use HTTPS instead of HTTP when talking to the camera.
        verify_ssl: Passed through to requests' ``verify`` — ``True``/``False``
            or a path to a CA bundle. Only meaningful with ``secure=True``.
        auth_method: ``"digest"`` (default, what most Axis firmware expects)
            or ``"basic"``.
        camera: Camera/channel number used by endpoints that take one.
    """

    def __init__(
        self,
        host: str,
        user: str,
        password: str,
        timeout: float | tuple[float, float] = 5.0,
        *,
        port: int | None = None,
        secure: bool = False,
        verify_ssl: bool | str = True,
        auth_method: str = "digest",
        camera: int = 1,
    ) -> None:
        normalized_host = self._validate_host(host, port)
        normalized_timeout = self._validate_timeout(timeout)
        if port is not None:
            validate_int_range(port, "port", 1, 65535)
        validate_int_range(camera, "camera", 1)
        if auth_method not in {"digest", "basic"}:
            raise ValueError(f"auth_method must be 'digest' or 'basic', got {auth_method!r}")

        self.host = normalized_host
        self.user = user
        self.password = password
        self.timeout = normalized_timeout
        self.camera = camera

        scheme = "https" if secure else "http"
        netloc = normalized_host if port is None else f"{normalized_host}:{port}"
        self.base_url = f"{scheme}://{netloc}/axis-cgi"

        self.session = requests.Session()
        if auth_method == "digest":
            self.session.auth = HTTPDigestAuth(user, password)
        else:
            self.session.auth = HTTPBasicAuth(user, password)
        self.session.verify = verify_ssl

        self.ptz = PTZControl(self)
        self.geolocation = GeolocationAPI(self)

    # ------------------------------------------------------------------
    # Request plumbing
    # ------------------------------------------------------------------
    @staticmethod
    def _validate_host(host: str, port: int | None) -> str:
        if not isinstance(host, str):
            raise ValueError("host must be a non-empty string")
        normalized = host.strip().rstrip("/")
        if not normalized:
            raise ValueError("host must be a non-empty string")

        bracketed_port = re.match(r"^\[[^]]+\]:\d+$", normalized)
        hostname_port = normalized.count(":") == 1 and normalized.rsplit(":", 1)[1].isdigit()
        if port is not None and (bracketed_port or hostname_port):
            raise ValueError("port must not be provided when host already includes a port")
        if normalized.count(":") >= 2 and not normalized.startswith("["):
            normalized = f"[{normalized}]"
        return normalized

    @staticmethod
    def _validate_timeout(
        timeout: float | tuple[float, float],
    ) -> float | tuple[float, float]:
        def validate_part(value: object) -> float:
            if isinstance(value, bool) or not isinstance(value, Real):
                raise ValueError("timeout values must be positive finite numbers")
            result = float(value)
            if not math.isfinite(result) or result <= 0:
                raise ValueError("timeout values must be positive finite numbers")
            return result

        if isinstance(timeout, tuple):
            if len(timeout) != 2:
                raise ValueError("timeout tuple must contain (connect, read)")
            return validate_part(timeout[0]), validate_part(timeout[1])
        return validate_part(timeout)

    def _request(
        self,
        endpoint: str,
        method: str = "GET",
        params: Mapping[str, Any] | None = None,
    ) -> requests.Response:
        """Send a request to a VAPIX endpoint and return the response.

        The transport is endpoint-agnostic: it sends exactly the parameters it
        is given. Endpoint-specific arguments (like ``ptz.cgi``'s ``camera``/
        ``html``/``timestamp``) belong in the feature layer that knows about
        them.

        Args:
            endpoint: Endpoint path relative to ``/axis-cgi``, e.g. ``com/ptz.cgi``.
            method: ``"GET"`` or ``"POST"``.
            params: Query parameters (GET) or form data (POST).

        Raises:
            VapixAuthenticationError: The camera returned HTTP 401.
            VapixPermissionError: The camera returned HTTP 403.
            VapixRequestError: The request failed at the network level or the
                camera returned another HTTP error status.
        """
        method = method.upper()
        if method not in _SUPPORTED_METHODS:
            raise ValueError(f"Unsupported HTTP method: {method!r}")

        url = f"{self.base_url}/{endpoint.lstrip('/')}"
        request_kwargs: dict[str, Any] = {"params": params} if method == "GET" else {"data": params}
        started = time.monotonic()
        try:
            response = self.session.request(method, url, timeout=self.timeout, **request_kwargs)
        except requests.RequestException as exc:
            logger.debug(
                "%s %s failed after %.1fms", method, url, (time.monotonic() - started) * 1000
            )
            raise VapixRequestError(f"Request to {url} failed: {exc}", url=url) from exc

        logger.debug(
            "%s %s -> HTTP %d (%.1fms)",
            method,
            url,
            response.status_code,
            (time.monotonic() - started) * 1000,
        )

        if response.status_code == 401:
            raise VapixAuthenticationError(
                f"Authentication failed for {url} (HTTP 401) — check user/password",
                status_code=401,
                url=url,
            )
        if response.status_code == 403:
            raise VapixPermissionError(
                f"Access denied for {url} (HTTP 403) — the account lacks privileges",
                status_code=403,
                url=url,
            )
        if response.status_code >= 400:
            raise VapixRequestError(
                f"Request to {url} failed with HTTP {response.status_code}",
                status_code=response.status_code,
                url=url,
            )
        return response

    def _request_text(
        self,
        endpoint: str,
        method: str = "GET",
        params: Mapping[str, Any] | None = None,
    ) -> str:
        """Send a request and return its decoded text body."""
        return self._request(endpoint, method=method, params=params).text

    def _request_bytes(
        self,
        endpoint: str,
        method: str = "GET",
        params: Mapping[str, Any] | None = None,
    ) -> bytes:
        """Send a request and return its raw byte body."""
        return self._request(endpoint, method=method, params=params).content

    # ------------------------------------------------------------------
    # General device helpers
    # ------------------------------------------------------------------
    def get_parameters(self, group: str | None = None) -> dict[str, str]:
        """List device parameters via ``param.cgi``.

        Args:
            group: Optional parameter group filter, e.g. ``"Properties.PTZ"``.

        Returns:
            Mapping of fully-qualified parameter names to their values.
        """
        params: dict[str, Any] = {"action": "list", "responseformat": "rfc"}
        if group is not None:
            params["group"] = group
        return parse_key_value(self._request_text("param.cgi", params=params))

    def get_parameter(self, name: str) -> str:
        """Return one device parameter by exact or ``root.``-prefixed name."""
        if not isinstance(name, str) or not name.strip():
            raise ValueError("name must be a non-empty string")
        name = name.strip()
        parameters = self.get_parameters(group=name)
        if name in parameters:
            return parameters[name]
        rooted_name = f"root.{name}"
        if rooted_name in parameters:
            return parameters[rooted_name]
        raise VapixResponseError(f"Parameter {name!r} was not present in the response")

    def update_parameters(self, values: Mapping[str, str | int | float | bool]) -> None:
        """Update one or more device parameters through ``param.cgi``."""
        if not isinstance(values, Mapping) or not values:
            raise ValueError("values must be a non-empty mapping")
        payload: dict[str, str | int | float] = {
            "action": "update",
            "responseformat": "rfc",
        }
        for key, value in values.items():
            if not isinstance(key, str) or not key.strip():
                raise ValueError("parameter names must be non-empty strings")
            payload[key] = "yes" if value is True else "no" if value is False else value
        response = self._request_text("param.cgi", method="POST", params=payload)
        if message := is_error_body(response):
            raise VapixResponseError(message, body=response)

    def get_snapshot(
        self,
        *,
        camera: int | None = None,
        resolution: str | None = None,
        compression: int | None = None,
    ) -> bytes:
        """Fetch a JPEG snapshot for the configured or selected camera."""
        selected_camera = self.camera if camera is None else camera
        validate_int_range(selected_camera, "camera", 1)
        params: dict[str, Any] = {"camera": selected_camera}
        if resolution is not None:
            params["resolution"] = resolution
        if compression is not None:
            params["compression"] = validate_int_range(compression, "compression", 0, 100)
        return self._request_bytes("jpg/image.cgi", params=params)

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------
    def close(self) -> None:
        """Close the underlying HTTP session."""
        self.session.close()

    def __enter__(self) -> VapixAPI:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()

    def __repr__(self) -> str:
        return f"{type(self).__name__}(host={self.host!r}, user={self.user!r})"
