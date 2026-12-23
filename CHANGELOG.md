# Changelog

All notable changes to `vapix-python` are documented here.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.3.0] - Unreleased

### Added
- `VapixPermissionError` for HTTP 403 responses (separate from `VapixAuthenticationError` for HTTP 401).
- `status_code` and `url` attributes on `VapixRequestError`; `error_code` and `body` attributes on `VapixResponseError`.
- Explicit `port` option, IPv6 host bracketing, and `(connect, read)` timeout tuple validation on `VapixAPI`.
- `VapixAPI.get_parameter()`, `VapixAPI.update_parameters()`, and `VapixAPI.get_snapshot()` (`jpg/image.cgi`).
- `PTZPosition` and `GeoPosition` frozen dataclasses.
- PTZ preset recall (`goto_preset_name`, `goto_preset_no`, `goto_device_preset`) and queries (`get_presets`, `get_limits`, `get_speed`, `get_capabilities`).
- PEP 561 `py.typed` marker and `mypy --strict` type checking in CI.
- Library `logging` (`NullHandler` at package root + redacted `DEBUG` HTTP tracing; no `print()`).
- Enforced standards via Ruff (`T20`, `LOG`, `G`, `S`, `C4`, `PIE`, `RET`, `PT`, `ARG`, `PERF`, `RUF`), 90% coverage gate (`pytest-cov`), and `.pre-commit-config.yaml`.
- Release workflow (PyPI Trusted Publishing on `v*` tags), Dependabot config, `CHANGELOG.md`, `CONTRIBUTING.md`, and `SECURITY.md`.

### Changed
- **Breaking:** Routed preset and home configuration (`set_preset_name`, `set_preset_no`, `rename_preset_no`, `remove_preset_name`, `remove_preset_no`, `set_device_preset`, `set_home`) to `com/ptzconfig.cgi`.
- **Breaking:** `ptz.get_position()` and `geolocation.get_position()` return frozen `PTZPosition` and `GeoPosition` dataclasses.
- **Breaking:** `geolocation.set_position()` is keyword-only, supports partial updates without clobbering `heading`, and formats coordinates as fixed-width zero-padded WGS-84 strings.
- **Breaking:** Mutating methods return `None` instead of always returning `True`.
- **Breaking:** HTTP 403 raises `VapixPermissionError` instead of `VapixAuthenticationError`.
- **Breaking:** `param.cgi` requests include `responseformat=rfc` and HTTP 200 `# Error:` bodies raise `VapixResponseError`.
- **Breaking:** Removed legacy `VapixAPI._send_request`.
- Strict validation for PTZ speeds (`1..100`), continuous speeds (`-100..100`), optical levels (`0..9999`), WGS-84 bounds, and geolocation boolean fields.
- Fixed Python 3.9 compatibility by adding `from __future__ import annotations` to `exceptions.py`.
- Supported both `<Location>` children and official `<GetSuccess>` sibling metadata elements in `geolocation/get.cgi` XML responses.

### Fixed
- Avoided creating a `requests.Session` when `VapixAPI(...)` initialization raises `ValueError`.
- Stopped `__repr__` from exposing credentials.

## [0.2.0] - 2026-07-06

### Changed
- **Breaking:** Removed CamelCase module paths; import from the package root (`from vapix_python import VapixAPI`).
- Applied per-request `timeout`, fixed `rename_preset_number` argument order, and fixed `ptz_enabled(channel)` query parameters.
- Switched project tooling to `uv`, added MIT license, typed API, mocked tests, and GitHub Actions CI.

## [0.1.0] - 2023-10-12

- Initial release with basic PTZ and geolocation wrappers.
