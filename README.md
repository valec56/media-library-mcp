# Media Library MCP

Read-only MCP server for a Jellyfin, Radarr, and Sonarr media library. It exposes a Streamable HTTP endpoint at `/mcp`, protected by a bearer token.

## Container image

The image is published to `ghcr.io/valec56/media-library-mcp`. Releases are created by pushing a version tag such as `v1.0.0`; the GitHub Actions workflow publishes semver tags and a commit SHA tag.

## Configuration

Required environment variables:

- `MCP_HOST`: public hostname used by the MCP server's transport security checks.
- `MCP_BEARER_TOKEN`: bearer token of at least 32 characters.
- `RADARR_API_KEY`, `SONARR_API_KEY`, `JELLYFIN_API_KEY`: API keys for their respective services.

Optional service URL defaults are `http://radarr:7878`, `http://sonarr:8989`, and `http://jellyfin:8096`. `JELLYFIN_PUBLIC_URL` sets the public playback link base.

## Build locally

```sh
docker build -t media-library-mcp:dev .
```

The container listens on port `8000`; `/health` is an unauthenticated health endpoint.
