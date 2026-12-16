"""Expose en HTTP authentifié les outils de consultation de la médiathèque."""

from __future__ import annotations

import hmac
import json
import os
from contextlib import asynccontextmanager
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


def required_env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"La variable {name} doit être configurée.")
    return value


MCP_TOKEN = required_env("MCP_BEARER_TOKEN")
if len(MCP_TOKEN) < 32:
    raise RuntimeError("MCP_BEARER_TOKEN doit contenir au moins 32 caractères.")
MCP_HOST = required_env("MCP_HOST").lower()

RADARR_URL = os.environ.get("RADARR_URL", "http://radarr:7878").rstrip("/")
RADARR_API_KEY = required_env("RADARR_API_KEY")
SONARR_URL = os.environ.get("SONARR_URL", "http://sonarr:8989").rstrip("/")
SONARR_API_KEY = required_env("SONARR_API_KEY")
JELLYFIN_URL = os.environ.get("JELLYFIN_URL", "http://jellyfin:8096").rstrip("/")
JELLYFIN_API_KEY = required_env("JELLYFIN_API_KEY")
JELLYFIN_PUBLIC_URL = os.environ.get("JELLYFIN_PUBLIC_URL", "").rstrip("/")

mcp = MCPServer(
    "Bibliothèque multimédia",
    instructions=(
        "Consultation uniquement des films et séries gérés par Radarr et Sonarr, "
        "avec leur disponibilité et leurs liens de visionnage Jellyfin. "
        "Aucun outil ne modifie les bibliothèques."
    ),
    version="1.0.0",
)


class BearerTokenMiddleware:
    """Protège les routes MCP avec un jeton Bearer partagé."""

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] != "http" or scope.get("path") == "/health":
            await self.app(scope, receive, send)
            return

        headers = dict(scope.get("headers", []))
        authorization = headers.get(b"authorization", b"").decode("latin-1")
        supplied = authorization[7:].strip() if authorization.lower().startswith("bearer ") else ""
        if not supplied or not hmac.compare_digest(supplied, MCP_TOKEN):
            response = JSONResponse({"error": "Authentification requise."}, status_code=401)
            await response(scope, receive, send)
            return

        await self.app(scope, receive, send)


def fetch_json(base_url: str, path: str, api_key: str, params: dict[str, Any] | None = None,
               jellyfin: bool = False) -> Any:
    query = urlencode({key: value for key, value in (params or {}).items() if value is not None})
    url = f"{base_url}/{path.lstrip('/')}"
    if query:
        url = f"{url}?{query}"
    headers = {"Accept": "application/json"}
    if jellyfin:
        headers["X-Emby-Token"] = api_key
    else:
        headers["X-Api-Key"] = api_key

    request = Request(url, headers=headers, method="GET")
    try:
        with urlopen(request, timeout=15) as response:
            return json.loads(response.read())
    except HTTPError as error:
        raise RuntimeError(f"Le service multimédia a répondu avec le statut HTTP {error.code}.") from None
    except (TimeoutError, URLError, json.JSONDecodeError):
        raise RuntimeError("Le service multimédia est indisponible ou a renvoyé une réponse invalide.") from None


def normalized(value: Any) -> str:
    return str(value or "").casefold().strip()


def limit_value(limit: int) -> int:
    return max(1, min(int(limit), 100))


def movie_records() -> list[dict[str, Any]]:
    return fetch_json(RADARR_URL, "/api/v3/movie", RADARR_API_KEY)


def series_records() -> list[dict[str, Any]]:
    return fetch_json(SONARR_URL, "/api/v3/series", SONARR_API_KEY)


@lru_cache(maxsize=1)
def jellyfin_server_id() -> str | None:
    info = fetch_json(JELLYFIN_URL, "/System/Info/Public", JELLYFIN_API_KEY, jellyfin=True)
    return info.get("Id")


def movie_summary(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "title": item.get("title"),
        "year": item.get("year"),
        "status": item.get("status"),
        "monitored": item.get("monitored"),
        "available": bool(item.get("hasFile")),
        "overview": item.get("overview"),
        "genres": item.get("genres", []),
    }


def series_summary(item: dict[str, Any]) -> dict[str, Any]:
    statistics = item.get("statistics") or {}
    return {
        "title": item.get("title"),
        "year": item.get("year"),
        "status": item.get("status"),
        "monitored": item.get("monitored"),
        "available_episodes": statistics.get("episodeFileCount", 0),
        "total_episodes": statistics.get("totalEpisodeCount", 0),
        "overview": item.get("overview"),
        "genres": item.get("genres", []),
    }


def to_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2)


@mcp.tool()
def search_movies(query: str, limit: int = 20) -> str:
    """Recherche des films dans la bibliothèque Radarr par titre."""
    term = normalized(query)
    matches = [item for item in movie_records() if term in normalized(item.get("title"))]
    matches.sort(key=lambda item: (normalized(item.get("title")), item.get("year") or 0))
    return to_json([movie_summary(item) for item in matches[:limit_value(limit)]])


@mcp.tool()
def list_movies(limit: int = 50, offset: int = 0, only_available: bool = False) -> str:
    """Liste les films Radarr, avec pagination et filtre de disponibilité."""
    items = movie_records()
    if only_available:
        items = [item for item in items if item.get("hasFile")]
    items.sort(key=lambda item: normalized(item.get("title")))
    start = max(0, int(offset))
    page = items[start:start + limit_value(limit)]
    return to_json({"total": len(items), "offset": start, "items": [movie_summary(item) for item in page]})


@mcp.tool()
def search_series(query: str, limit: int = 20) -> str:
    """Recherche des séries dans la bibliothèque Sonarr par titre."""
    term = normalized(query)
    matches = [item for item in series_records() if term in normalized(item.get("title"))]
    matches.sort(key=lambda item: (normalized(item.get("title")), item.get("year") or 0))
    return to_json([series_summary(item) for item in matches[:limit_value(limit)]])


@mcp.tool()
def list_series(limit: int = 50, offset: int = 0, only_available: bool = False) -> str:
    """Liste les séries Sonarr, avec pagination et filtre de disponibilité."""
    items = series_records()
    if only_available:
        items = [item for item in items if (item.get("statistics") or {}).get("episodeFileCount", 0) > 0]
    items.sort(key=lambda item: normalized(item.get("title")))
    start = max(0, int(offset))
    page = items[start:start + limit_value(limit)]
    return to_json({"total": len(items), "offset": start, "items": [series_summary(item) for item in page]})


@mcp.tool()
def search_jellyfin(query: str, media_type: str = "all", limit: int = 20) -> str:
    """Recherche les films et séries disponibles dans Jellyfin."""
    item_types = {
        "movie": "Movie",
        "series": "Series",
        "all": "Movie,Series",
    }
    selected_type = normalized(media_type)
    if selected_type not in item_types:
        raise ValueError("media_type doit valoir all, movie ou series.")

    result = fetch_json(
        JELLYFIN_URL,
        "/Items",
        JELLYFIN_API_KEY,
        params={
            "searchTerm": query,
            "IncludeItemTypes": item_types[selected_type],
            "Recursive": "true",
            "Limit": limit_value(limit),
            "Fields": "Overview,Genres,ProductionYear,DateCreated",
        },
        jellyfin=True,
    )
    server_id = jellyfin_server_id() if JELLYFIN_PUBLIC_URL else None
    items = []
    for item in result.get("Items", []):
        item_id = item.get("Id")
        item_type = item.get("Type")
        items.append({
            "title": item.get("Name"),
            "year": item.get("ProductionYear"),
            "type": item_type,
            "overview": item.get("Overview"),
            "genres": item.get("Genres", []),
            "jellyfin_id": item_id,
            "watch_url": (
                f"{JELLYFIN_PUBLIC_URL}/web/index.html#!/details?id={item_id}&serverId={server_id}"
                if JELLYFIN_PUBLIC_URL and item_id and server_id else None
            ),
        })
    return to_json({"total": result.get("TotalRecordCount", len(items)), "items": items})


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
