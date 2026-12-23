# Security Policy

## Reporting a Vulnerability

If you discover a security vulnerability in `vapix-python`, please avoid opening a public issue with exploit details or credentials. Report it privately through GitHub's Security Advisories tab on this repository (or contact the maintainer directly if unavailable).

## Security Notes

- Always prefer HTTPS (`secure=True` with `verify_ssl=True` or a CA bundle path) when talking to cameras outside an isolated LAN.
- `VapixAPI` defaults to HTTP Digest authentication (`auth_method="digest"`), avoiding plaintext Basic credentials on the wire.
- Never commit camera hostnames, usernames, passwords, or raw snapshots containing sensitive scenes to issues or pull requests.
