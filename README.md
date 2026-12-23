# vapix-python

[![CI](https://github.com/derens99/vapix-python/actions/workflows/ci.yml/badge.svg)](https://github.com/derens99/vapix-python/actions/workflows/ci.yml)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

A Python wrapper for the [VAPIX API](https://developer.axis.com/vapix/) by Axis Communications, providing a clean, typed interface for controlling Axis network cameras.

## Features

- **PTZ control** — typed position queries; absolute, relative, and continuous pan/tilt/zoom moves; focus, iris, brightness, presets, and home position using the correct live and configuration endpoints.
- **Geolocation** — typed position and heading queries plus standards-compliant partial updates.
- **Device helpers** — read and update parameters through `param.cgi`, and fetch JPEG snapshots.
- **Solid HTTP layer** — one authenticated session (digest or basic auth), HTTP or HTTPS, configurable ports and camera channels, real per-request timeouts, and typed exceptions.
- **Typed and tested** — full type hints and a mocked test suite that runs without camera hardware.

## Installation

PyPI currently hosts the legacy `0.0.1` release. Version `0.3.0` is prepared from source pending its PyPI release:

```bash
pip install git+https://github.com/derens99/vapix-python.git
```

Or for local development (using [uv](https://docs.astral.sh/uv/)):

```bash
git clone https://github.com/derens99/vapix-python.git
cd vapix-python
uv sync
```

## Quick start

```python
from vapix_python import VapixAPI

with VapixAPI("192.168.0.90", "root", "your-password") as api:
    # PTZPosition is a frozen dataclass with pan, tilt, zoom, focus,
    # iris, brightness, autofocus, and autoiris attributes.
    position = api.ptz.get_position()
    print(position.pan, position.tilt, position.zoom)

    # Move the camera
    api.ptz.absolute_move(pan=90, tilt=0, zoom=500, speed=50)
    api.ptz.go_home(speed=100)

    # Recall and inspect server presets through com/ptz.cgi.
    api.ptz.goto_preset_name("Entrance", speed=50)
    api.ptz.goto_preset_no(2)
    presets = api.ptz.get_presets()  # {1: "Home", 2: "Entrance", ...}

    # Configure presets through com/ptzconfig.cgi.
    api.ptz.set_preset_name("Entrance")
    api.ptz.set_preset_no(2)
    api.ptz.rename_preset_no(2, "Loading dock")
    api.ptz.remove_preset_name("Entrance")
    api.ptz.remove_preset_no(2)
    api.ptz.set_home(preset_name="Home")

    # GeoPosition is a frozen dataclass. Optional attributes include heading,
    # text, std_dev_position, and std_dev_heading.
    location = api.geolocation.get_position()
    print(
        location.lat,
        location.lon,
        location.heading,
        location.valid_position,
        location.valid_heading,
        location.text,
        location.std_dev_position,
        location.std_dev_heading,
    )

    # Keyword-only partial updates; lat/lon are encoded as fixed-width,
    # zero-padded WGS-84 values before being sent.
    api.geolocation.set_position(
        lat=40.7128,
        lon=-74.0060,
        heading=180,
        text="Main entrance",
    )

    # Device parameters
    brand = api.get_parameters(group="Brand")
    model = api.get_parameter("root.Brand.ProdFullName")
    api.update_parameters({"root.ImageSource.I0.Sensor.Brightness": 50})

    # JPEG bytes, optionally selecting a channel and image settings
    jpeg = api.get_snapshot(camera=1, resolution="1920x1080", compression=20)
```

### Connection options

```python
api = VapixAPI(
    "cam.example.com",
    "root",
    "your-password",
    port=8443,              # optional explicit port
    secure=True,            # use HTTPS
    verify_ssl=False,       # True, False, or a path to a CA bundle
    auth_method="digest",  # "digest" (default) or "basic"
    timeout=(3, 10),        # seconds, or a (connect, read) tuple
    camera=2,               # default camera/channel for endpoint calls
)
```

### Error handling

```python
from vapix_python import (
    VapixAPI,
    VapixAuthenticationError,
    VapixPermissionError,
    VapixRequestError,
    VapixResponseError,
)

try:
    with VapixAPI("192.168.0.90", "root", "wrong") as api:
        api.ptz.get_position()
except VapixAuthenticationError:  # HTTP 401
    print("Bad credentials")
except VapixPermissionError:  # HTTP 403
    print("The account lacks permission")
except VapixRequestError as exc:
    print(f"Camera unreachable or returned an error: {exc}")
except VapixResponseError as exc:
    # Parse failures and VAPIX error responses; XML errors may provide a code.
    print(f"Camera rejected the operation ({exc.error_code}): {exc}")
```

## Development

The project uses [uv](https://docs.astral.sh/uv/) for dependency management:

```bash
uv sync --group dev          # create .venv and install package + dev tools
uv run ruff check .          # lint
uv run ruff format --check . # check formatting
uv run mypy src              # type check
uv run pytest                # run the test suite (no camera required)
uv build                     # build sdist and wheel
```

See [CHANGELOG.md](CHANGELOG.md), [CONTRIBUTING.md](CONTRIBUTING.md), and
[SECURITY.md](SECURITY.md) for release notes, contributor guidelines, and
security reporting.

## Migrating from 0.2.x to 0.3.0

Version 0.3.0 aligns behavior with real Axis VAPIX devices. The following are
breaking changes:

- Preset recall still uses `com/ptz.cgi`, but preset creation, renaming, removal, and home configuration now use Axis's required `com/ptzconfig.cgi` endpoint.
- Geolocation latitude and longitude updates use fixed-width, zero-padded WGS-84 formatting. `geolocation.set_position(...)` is keyword-only, accepts partial updates, and returns `None`.
- `ptz.get_position()` and `geolocation.get_position()` return frozen `PTZPosition` and `GeoPosition` dataclasses. Access values through attributes rather than tuples or dictionaries.
- Successful mutating operations return `None`; callers should no longer depend on raw response strings.
- HTTP 200 response bodies beginning with `# Error:` are treated as VAPIX failures and raise `VapixResponseError` instead of appearing successful.
- `param.cgi` requests now include `responseformat=rfc`, matching the key/value parser and actual Axis responses.
- HTTP 403 now raises the distinct `VapixPermissionError`; `VapixAuthenticationError` is reserved for HTTP 401. Both remain subclasses of `VapixRequestError`.
- The private compatibility method `VapixAPI._send_request` was removed. Feature code should use the appropriate public API; transport integrations that truly need decoded response text can use the private `_request_text` method.

These changes correct endpoint routing, wire formats, response parsing, and
error classification so behavior matches Axis VAPIX cameras rather than only
mocked or legacy assumptions.

## Migrating from 0.1.x

Import from the package root — the old CamelCase module paths were removed
(keeping them silently corrupted the package namespace when both import
styles were used in one process):

```python
from vapix_python.VapixAPI import VapixAPI   # 0.1.x — no longer works
from vapix_python import VapixAPI            # 0.2.0 and later
```

Notable fixes in 0.2.0:

- Request timeouts are now actually applied (previously the `timeout` argument was silently ignored, so calls could hang forever).
- `PTZControl.rename_preset_number(number, name)` now sends the number and name in the correct fields (they were swapped).
- `PTZControl.ptz_enabled(channel)` now actually queries the given channel (`info=1&camera=<channel>`; previously the channel was sent as the `info` value).
- PTZ commands the camera rejects with an `Error: ...` body now raise `VapixResponseError` instead of silently returning success.
- Geolocation responses are parsed robustly (namespaced XML supported, no stray `print()` output) and camera-reported errors raise `VapixResponseError`.
- Errors are raised as `vapix_python` exception types; `VapixRequestError` still subclasses `requests.RequestException`, so existing `except requests.RequestException:` handlers keep working.
- HTTP 401 and 403 raised `VapixAuthenticationError` in 0.2.0; as described above, 0.3.0 distinguishes insufficient privileges with `VapixPermissionError`.
