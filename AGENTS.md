# AGENTS.md

Guidance for coding agents working in this repository.

## Project Overview

Media Library MCP is a read-only [Model Context Protocol](https://modelcontextprotocol.io/) server written in Python. It exposes an authenticated Streamable HTTP endpoint at `/mcp` and an unauthenticated `/health` endpoint for browsing Radarr movies, Sonarr series, and searching Jellyfin.

- **Runtime**: Python `3.15.3` (see `Dockerfile` and `.github/workflows/ci.yml`)
- **Framework**: `mcp` (`MCPServer`), Starlette, Uvicorn, and Python stdlib (`urllib.request`, `hmac`, `json`, `os`, `logging`)

## Repository Layout

- `server.py` — Application entrypoint: environment validation, `Service` HTTP client, `BearerTokenMiddleware`, MCP tools, and Starlette `app`.
- `tests/` — `pytest` test suite (`tests/test_auth.py`, `tests/test_tools.py`).
- `requirements.in` — Direct runtime dependencies.
- `requirements.txt` — Hash-pinned lockfile used by CI and `Dockerfile`.
- `Dockerfile` — Non-root container image (`uid 10001`), installs with `--require-hashes`.
- `.github/workflows/ci.yml` — Runs `pytest` on pull requests and pushes to `main`.
- `.github/workflows/publish.yml` — Builds, scans (Trivy), pushes, and attests container images on `v*` tags.
- `specs/` — Feature plans and specifications.

## Common Commands

Install dependencies and run tests:

```sh
pip install --require-hashes -r requirements.txt
pip install pytest httpx
python -m pytest tests
```

Regenerate `requirements.txt` after editing `requirements.in` (keep `--python-version` aligned with `Dockerfile` and `.github/workflows/ci.yml`):

```sh
uv pip compile requirements.in --generate-hashes --python-version=3.15.3 --universal --output-file=requirements.txt
```

Build the container locally:

```sh
docker build -t media-library-mcp:dev .
```

## Architecture & Conventions

- **Read-only by design**: All MCP tools are strictly read-only (`Service.get` only performs HTTP `GET` requests). Do not add mutating upstream calls unless explicitly requested, and keep `MCPServer(..., instructions=...)` and `README.md` accurate.
- **Import-time configuration**: `server.py` validates required environment variables (`MCP_BEARER_TOKEN` >= 32 chars, `MCP_HOST`, `RADARR_API_KEY`, `SONARR_API_KEY`, `JELLYFIN_API_KEY`) at module import time via `required_env()`. Tests must populate these variables in `os.environ` before importing `server`.
- **No live network calls in tests**: Mock `server.Service.get` or `server.urlopen` in unit tests; use Starlette `TestClient` with `base_url="https://mcp.example.test"` matching `MCP_HOST` for HTTP/auth tests.
- **Pagination & input handling**: Use `normalized()` for case-insensitive string matching and `limit_value()` to clamp `limit` to `1..100`. Return JSON strings with `ensure_ascii=False, indent=2`.
- **Typing & style**: Use `from __future__ import annotations`, explicit type annotations, and `dataclass(frozen=True)` for immutable structures.

## Security Requirements

- **Authentication**: `BearerTokenMiddleware` protects every HTTP route except `/health`, comparing `Bearer` tokens as bytes with `hmac.compare_digest`. Preserve this behavior.
- **DNS rebinding protection**: `mcp.streamable_http_app` enforces `TransportSecuritySettings` with `allowed_hosts=[MCP_HOST]` and `allowed_origins=[f"https://{MCP_HOST}"]`.
- **Secret-safe logging**: Never log full request URLs (they may contain search terms or tokens), query parameters, or API keys. Log only service name, path, status code, or exception type.
- **Container & dependencies**: Keep `Dockerfile` running as non-root (`10001:10001`) and installing via `--require-hashes`. If `server.py` is split into multiple files or modules, update `COPY` in `Dockerfile` accordingly.

## Documentation & Verification

- Update `README.md` whenever MCP tools, parameters, or environment variables change.
- Run `python -m pytest tests` after any code change and verify all tests pass before finishing.
