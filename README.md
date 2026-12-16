# Media Library MCP

Read-only MCP server for a Jellyfin, Radarr, and Sonarr media library. It exposes a Streamable HTTP endpoint at `/mcp`, protected by a bearer token.

## Tools

| Tool | Purpose |
| --- | --- |
| `list_movies(query, limit, offset, only_available)` | Radarr movies, filtered by title substring and availability, paginated. |
| `list_series(query, limit, offset, only_available)` | Sonarr series, same filters. |
| `search_jellyfin(query, media_type, limit)` | Jellyfin search (`media_type`: `all`, `movie` or `series`), with watch links when `JELLYFIN_PUBLIC_URL` is set. |

`limit` is capped at 100. No tool modifies the libraries.

## Configuration

Required environment variables:

- `MCP_HOST`: public hostname only (for example `mcp.example.com`, no scheme and no port). Used for the Host/Origin checks, so it must match what the reverse proxy forwards.
- `MCP_BEARER_TOKEN`: shared secret of at least 32 characters. Generate one with `openssl rand -hex 32`.
- `RADARR_API_KEY`, `SONARR_API_KEY`, `JELLYFIN_API_KEY`: API keys for their respective services.

Optional:

- `RADARR_URL`, `SONARR_URL`, `JELLYFIN_URL`: default to `http://radarr:7878`, `http://sonarr:8989` and `http://jellyfin:8096`.
- `JELLYFIN_PUBLIC_URL`: base URL of the public Jellyfin web UI, used to build `watch_url`.

## Deployment

The container listens on port `8000` over plain HTTP. The bearer token travels in clear text, so **always put it behind a TLS-terminating reverse proxy**. `/health` is the only unauthenticated endpoint.

Clients must send `Authorization: Bearer <MCP_BEARER_TOKEN>` to `https://<MCP_HOST>/mcp`.

## Container image

The image is published to `ghcr.io/valec56/media-library-mcp`. Releases are created by pushing a version tag such as `v1.0.0`; the GitHub Actions workflow publishes the semver tag and a commit SHA tag.

```sh
docker build -t media-library-mcp:dev .
```

Each published image carries a signed build provenance attestation. Verify it with:

```sh
gh attestation verify oci://ghcr.io/valec56/media-library-mcp:<version> --owner valec56
```

The image defines a `HEALTHCHECK` on `/health`. Upstream errors (Radarr, Sonarr, Jellyfin) are logged to stderr with the service name and HTTP status only, never URLs or API keys.

## Dependencies

Direct dependencies are listed in `requirements.in`. `requirements.txt` is the generated lock file, with hashes, and the image installs it with `--require-hashes`. Renovate keeps it up to date (see `renovate.json`). To regenerate it by hand:

```sh
uv pip compile requirements.in --generate-hashes --python-version 3.15 --universal -o requirements.txt
```

Keep `--python-version` in line with the Python version of the `Dockerfile` base image.

## Tests

```sh
pip install -r requirements.txt pytest httpx
python -m pytest tests
```
