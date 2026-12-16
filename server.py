"""Expose authenticated HTTP tools for browsing the media library."""

from __future__ import annotations

import hmac
import json
import logging
import os
from collections.abc import Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from functools import lru_cache
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.responses import JSONResponse, Response
from starlette.routing import Mount, Route

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("media-library")


def required_env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"The {name} environment variable must be set.")
    return value


MCP_TOKEN = required_env("MCP_BEARER_TOKEN").encode()
if len(MCP_TOKEN) < 32:
    raise RuntimeError("MCP_BEARER_TOKEN must be at least 32 characters long.")
MCP_HOST = required_env("MCP_HOST").lower()
JELLYFIN_PUBLIC_URL = os.environ.get("JELLYFIN_PUBLIC_URL", "").rstrip("/")


@dataclass(frozen=True)
class Service:
    """A backend HTTP API, authenticated by an API key sent in a header."""

    name: str
    url: str
    key: str
    header: str

    def get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        query = urlencode({k: v for k, v in (params or {}).items() if v is not None})
        url = f"{self.url}/{path.lstrip('/')}" + (f"?{query}" if query else "")
        request = Request(url, headers={"Accept": "application/json", self.header: self.key})
        try:
            with urlopen(request, timeout=15) as response:
                return json.loads(response.read())
        except HTTPError as error:
            # Log the service and status only: never the URL (search terms) or the API key.
            logger.warning("%s returned HTTP %s for %s", self.name, error.code, path)
            raise RuntimeError(f"The media service returned HTTP status {error.code}.") from None
        except (TimeoutError, URLError, json.JSONDecodeError) as error:
            logger.warning("%s unavailable or invalid response for %s: %s", self.name, path, type(error).__name__)
            raise RuntimeError("The media service is unavailable or returned an invalid response.") from None


def service_from_env(name: str, default_url: str, header: str) -> Service:
    return Service(
        name=name.lower(),
        url=os.environ.get(f"{name}_URL", default_url).rstrip("/"),
        key=required_env(f"{name}_API_KEY"),
        header=header,
    )


RADARR = service_from_env("RADARR", "http://radarr:7878", "X-Api-Key")
SONARR = service_from_env("SONARR", "http://sonarr:8989", "X-Api-Key")
JELLYFIN = service_from_env("JELLYFIN", "http://jellyfin:8096", "X-Emby-Token")

mcp = MCPServer(
    "Media Library",
    instructions=(
        "Read-only access to movies and series managed by Radarr and Sonarr, "
        "including their availability and Jellyfin watch links. "
        "No tools modify the libraries."
    ),
    version="1.0.0",
)


class BearerTokenMiddleware:
    """Protect MCP routes with a shared Bearer token."""

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] != "http" or scope.get("path") == "/health":
            await self.app(scope, receive, send)
            return

        # Compare bytes: hmac.compare_digest raises TypeError on non-ASCII str.
        authorization = dict(scope.get("headers", [])).get(b"authorization", b"")
        scheme, _, supplied = authorization.partition(b" ")
        if scheme.lower() != b"bearer" or not hmac.compare_digest(supplied.strip(), MCP_TOKEN):
            response = JSONResponse({"error": "Authentication required."}, status_code=401)
            await response(scope, receive, send)
            return

        await self.app(scope, receive, send)


def normalized(value: Any) -> str:
    return str(value or "").casefold().strip()


def limit_value(limit: int) -> int:
    return max(1, min(limit, 100))


@lru_cache(maxsize=1)
def jellyfin_server_id() -> str | None:
    return JELLYFIN.get("/System/Info/Public").get("Id")


def common_summary(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "title": item.get("title"),
        "year": item.get("year"),
        "status": item.get("status"),
        "monitored": item.get("monitored"),
        "overview": item.get("overview"),
        "genres": item.get("genres", []),
    }


def movie_summary(item: dict[str, Any]) -> dict[str, Any]:
    return {**common_summary(item), "available": bool(item.get("hasFile"))}


def series_summary(item: dict[str, Any]) -> dict[str, Any]:
    statistics = item.get("statistics") or {}
    return {
        **common_summary(item),
        "available_episodes": statistics.get("episodeFileCount", 0),
        "total_episodes": statistics.get("totalEpisodeCount", 0),
    }


def list_library(
    service: Service, path: str, summary: Callable[[dict[str, Any]], dict[str, Any]],
    is_available: Callable[[dict[str, Any]], bool],
    query: str, limit: int, offset: int, only_available: bool,
) -> str:
    items = service.get(path)
    term = normalized(query)
    if term:
        items = [item for item in items if term in normalized(item.get("title"))]
    if only_available:
        items = [item for item in items if is_available(item)]
    items.sort(key=lambda item: (normalized(item.get("title")), item.get("year") or 0))
    start = max(0, offset)
    page = items[start:start + limit_value(limit)]
    return json.dumps(
        {"total": len(items), "offset": start, "items": [summary(item) for item in page]},
        ensure_ascii=False, indent=2,
    )


@mcp.tool()
def list_movies(query: str = "", limit: int = 20, offset: int = 0, only_available: bool = False) -> str:
    """List Radarr movies, optionally filtered by title substring and availability. Paginated."""
    return list_library(
        RADARR, "/api/v3/movie", movie_summary, lambda item: bool(item.get("hasFile")),
        query, limit, offset, only_available,
    )


@mcp.tool()
def list_series(query: str = "", limit: int = 20, offset: int = 0, only_available: bool = False) -> str:
    """List Sonarr series, optionally filtered by title substring and availability. Paginated."""
    return list_library(
        SONARR, "/api/v3/series", series_summary,
        lambda item: (item.get("statistics") or {}).get("episodeFileCount", 0) > 0,
        query, limit, offset, only_available,
    )


def watch_url(item_id: str | None) -> str | None:
    server_id = jellyfin_server_id() if JELLYFIN_PUBLIC_URL else None
    if not (item_id and server_id):
        return None
    return f"{JELLYFIN_PUBLIC_URL}/web/index.html#!/details?id={item_id}&serverId={server_id}"


@mcp.tool()
def search_jellyfin(query: str, media_type: str = "all", limit: int = 20) -> str:
    """Search for movies and series available in Jellyfin."""
    item_types = {"movie": "Movie", "series": "Series", "all": "Movie,Series"}
    selected_type = normalized(media_type)
    if selected_type not in item_types:
        raise ValueError("media_type must be 'all', 'movie', or 'series'.")

    result = JELLYFIN.get("/Items", {
        "searchTerm": query,
        "IncludeItemTypes": item_types[selected_type],
        "Recursive": "true",
        "Limit": limit_value(limit),
        "Fields": "Overview,Genres,ProductionYear,DateCreated",
    })
    items = [
        {
            "title": item.get("Name"),
            "year": item.get("ProductionYear"),
            "type": item.get("Type"),
            "overview": item.get("Overview"),
            "genres": item.get("Genres", []),
            "jellyfin_id": item.get("Id"),
            "watch_url": watch_url(item.get("Id")),
        }
        for item in result.get("Items", [])
    ]
    return json.dumps(
        {"total": result.get("TotalRecordCount", len(items)), "items": items},
        ensure_ascii=False, indent=2,
    )


async def health(_: Any) -> Response:
    return JSONResponse({"status": "ok"})


mcp_app = mcp.streamable_http_app(
    stateless_http=True,
    transport_security=TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=[MCP_HOST],
        allowed_origins=[f"https://{MCP_HOST}"],
    ),
)


@asynccontextmanager
async def lifespan(_: Starlette):
    async with mcp.session_manager.run():
        yield


app = Starlette(
    routes=[
        Route("/health", health, methods=["GET"]),
        Mount("/", app=mcp_app),
    ],
    middleware=[Middleware(BearerTokenMiddleware)],
    lifespan=lifespan,
)
