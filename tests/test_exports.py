"""Smoke tests for the package's public exports and typing marker."""

from pathlib import Path

import vapix_python
from vapix_python import (
    VapixAPI,
    VapixAuthenticationError,
    VapixPermissionError,
    VapixRequestError,
)


def test_version() -> None:
    assert vapix_python.__version__ == "0.3.0"


def test_all_exports_are_importable() -> None:
    for name in vapix_python.__all__:
        assert getattr(vapix_python, name) is not None


def test_package_includes_typing_marker() -> None:
    package_dir = Path(vapix_python.__file__).parent
    assert (package_dir / "py.typed").is_file()


def test_legacy_send_request_shim_is_removed() -> None:
    assert not hasattr(VapixAPI, "_send_request")
    with VapixAPI("cam.local", "root", "secret") as api:
        assert not hasattr(api, "_send_request")


def test_permission_error_has_distinct_hierarchy() -> None:
    assert issubclass(VapixPermissionError, VapixRequestError)
    assert not issubclass(VapixPermissionError, VapixAuthenticationError)
