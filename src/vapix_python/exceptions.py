"""Exception types raised by the vapix-python library."""

from __future__ import annotations

import requests


class VapixError(Exception):
    """Base class for all errors raised by vapix-python."""


class VapixRequestError(VapixError, requests.RequestException):
    """The HTTP request to the camera failed (network error or HTTP error status).

    Also subclasses :class:`requests.RequestException` so pre-0.2.0 code that
    catches ``requests.RequestException`` keeps working.
    """

    def __init__(
        self,
        message: str = "",
        *,
        status_code: int | None = None,
        url: str | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.url = url


class VapixAuthenticationError(VapixRequestError):
    """The camera rejected the supplied credentials (HTTP 401)."""


class VapixPermissionError(VapixRequestError):
    """The authenticated account lacks sufficient privileges (HTTP 403)."""


class VapixResponseError(VapixError):
    """The camera returned a response that could not be parsed or reported an error."""

    def __init__(
        self,
        message: str = "",
        *,
        error_code: str | None = None,
        body: str | None = None,
    ) -> None:
        super().__init__(message)
        self.error_code = error_code
        self.body = body
