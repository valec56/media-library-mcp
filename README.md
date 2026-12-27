# Media Library MCP

A read-only [Model Context Protocol](https://modelcontextprotocol.io/) server for browsing movies and series managed by Radarr and Sonarr, and searching media in Jellyfin. It exposes an authenticated Streamable HTTP endpoint at `/mcp`.

## Features

- List and search movies and series, with pagination and optional availability filtering.
- Search Jellyfin for movies, series, or both, with watch links when configured.
- Protect the MCP endpoint with a shared bearer token.
- Expose an unauthenticated `/health` endpoint for container health checks.

All tools are read-only and do not modify your libraries.

## MCP tools

| Tool | Parameters | Description |
| --- | --- | --- |
| `list_movies` | `query=""`, `limit=20`, `offset=0`, `only_available=false` | List Radarr movies, optionally matching a title substring and availability. |
| `list_series` | `query=""`, `limit=20`, `offset=0`, `only_available=false` | List Sonarr series, optionally matching a title substring and availability. |
| `search_jellyfin` | `query`, `media_type="all"`, `limit=20` | Search Jellyfin; `media_type` can be `all`, `movie`, or `series`. |

The maximum `limit` is 100. List tools return the total number of matching items, the requested offset, and the current page of results.

## Configuration

Required environment variables:

| Variable | Description |
| --- | --- |
| `MCP_HOST` | Public hostname used for Host and Origin validation, without a scheme or port (for example, `mcp.example.com`). |
| `MCP_BEARER_TOKEN` | Shared bearer token, at least 32 bytes long. Generate one with `openssl rand -hex 32`. |
| `RADARR_API_KEY` | Radarr API key. |
| `SONARR_API_KEY` | Sonarr API key. |
| `JELLYFIN_API_KEY` | Jellyfin API key. |

Optional variables:

| Variable | Default | Description |
| --- | --- | --- |
| `RADARR_URL` | `http://radarr:7878` | Radarr base URL. |
| `SONARR_URL` | `http://sonarr:8989` | Sonarr base URL. |
| `JELLYFIN_URL` | `http://jellyfin:8096` | Jellyfin base URL. |
| `JELLYFIN_PUBLIC_URL` | unset | Public Jellyfin web UI base URL. When set, search results include `watch_url` links. |

## Deployment

The container listens on port `8000` over HTTP. Put it behind a TLS-terminating reverse proxy; bearer tokens must be sent over HTTPS. The `/health` endpoint is the only unauthenticated route.

MCP clients connect to `https://<MCP_HOST>/mcp` and send this header:

```http
Authorization: Bearer <MCP_BEARER_TOKEN>
```

Build the container locally:

```sh
docker build -t media-library-mcp:dev .
```

Version tags (`v*`) trigger a GitHub Actions workflow that scans and publishes the image to `ghcr.io/valec56/media-library-mcp`. Published images include a build provenance attestation. Verify one with:

```sh
gh attestation verify oci://ghcr.io/valec56/media-library-mcp:<version> --owner valec56
```

## Development

Direct dependencies are listed in `requirements.in`; `requirements.txt` is the generated, hash-pinned lock file used by the image. Regenerate it with:

```sh
uv pip compile requirements.in --generate-hashes --python-version=3.15.3 --universal --output-file=requirements.txt
```

Keep `--python-version` aligned with the Python version in the `Dockerfile`.

Run the test suite with:

```sh
pip install -r requirements.txt pytest httpx
python -m pytest tests
```

## License

This project is licensed under the MIT License. See [LICENSE](LICENSE) for details.
