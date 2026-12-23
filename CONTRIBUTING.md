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
uv run pytest --cov=vapix_python --cov-report=term-missing --cov-fail-under=90
uv build
```

## Guidelines

- Keep Python 3.9+ compatibility (`from __future__ import annotations` in modules using PEP 604 unions or built-in generics).
- Use `logging.getLogger(__name__)` for diagnostics — never `print()` (enforced by Ruff `T20`) and never log credentials, passwords, or auth headers.
- Reject DTD/entity declarations before parsing untrusted XML (enforced with Ruff `S314`).
- Prefer mocked unit tests that match real Axis VAPIX wire formats (for example `com/ptz.cgi` vs `com/ptzconfig.cgi`, HTTP 200 `# Error:` bodies, and zero-padded WGS-84 coordinates). Use `match=...` on `pytest.raises(...)` (enforced by Ruff `PT011`).
- Document breaking changes and user-visible behavior updates in `README.md` and `CHANGELOG.md`.
- Note in your PR whether a change was tested against physical camera hardware or mocks only.
