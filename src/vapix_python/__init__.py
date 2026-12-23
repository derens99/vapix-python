"""Python wrapper for the Axis Communications VAPIX camera API."""

import logging

from .exceptions import (
    VapixAuthenticationError,
    VapixError,
    VapixPermissionError,
    VapixRequestError,
    VapixResponseError,
)
from .geolocation_api import GeolocationAPI, GeoPosition
from .ptz_control import PTZControl, PTZPosition
from .vapix_api import VapixAPI

logging.getLogger(__name__).addHandler(logging.NullHandler())

__version__ = "0.3.0"

__all__ = [
    "GeoPosition",
    "GeolocationAPI",
    "PTZControl",
    "PTZPosition",
    "VapixAPI",
    "VapixAuthenticationError",
    "VapixError",
    "VapixPermissionError",
    "VapixRequestError",
    "VapixResponseError",
    "__version__",
]
