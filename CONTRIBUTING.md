# Contributing

Contributions are welcome. The entire test suite uses mocked HTTP responses and runs without physical Axis camera hardware.

## Setup

Install [uv](https://docs.astral.sh/uv/), then sync the environment:

```bash
uv sync --group dev
```

## Checks

Run these before opening a pull request:

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy src
uv run pytest
uv build
```

## Guidelines

- Keep Python 3.9+ compatibility (`from __future__ import annotations` in modules using PEP 604 unions or built-in generics).
- Prefer mocked unit tests that match real Axis VAPIX wire formats (for example `com/ptz.cgi` vs `com/ptzconfig.cgi`, HTTP 200 `# Error:` bodies, and zero-padded WGS-84 coordinates).
- Document breaking changes and user-visible behavior updates in `README.md` and `CHANGELOG.md`.
- Note in your PR whether a change was tested against physical camera hardware or mocks only.
