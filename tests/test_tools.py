import json
import os
import sys
from pathlib import Path

os.environ.update(
    MCP_BEARER_TOKEN="t" * 32,
    MCP_HOST="mcp.example.test",
    RADARR_API_KEY="x",
    SONARR_API_KEY="x",
    JELLYFIN_API_KEY="x",
)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest

import server

MOVIES = [
    {"title": "Zorro", "year": 1998, "hasFile": True},
    {"title": "Alien", "year": 1979, "hasFile": False},
    {"title": "Aliens", "year": 1986, "hasFile": True},
]


def test_list_movies_filters_sorts_and_paginates(monkeypatch):
    monkeypatch.setattr(server.Service, "get", lambda self, path, params=None: list(MOVIES))

    result = json.loads(server.list_movies(query="ALIEN", only_available=True))
    assert [m["title"] for m in result["items"]] == ["Aliens"]

    result = json.loads(server.list_movies(limit=1, offset=1))
    assert result["total"] == 3
    assert [m["title"] for m in result["items"]] == ["Aliens"]


def test_upstream_error_is_logged_without_secrets(monkeypatch, caplog):
    from urllib.error import HTTPError

    def fail(request, timeout):
        raise HTTPError(request.full_url, 503, "unavailable", {}, None)

    monkeypatch.setattr(server, "urlopen", fail)
    service = server.Service(name="radarr", url="http://radarr:7878", key="SECRETKEY123", header="X-Api-Key")
    with caplog.at_level("WARNING", logger="media-library"):
        with pytest.raises(RuntimeError, match="HTTP status 503"):
            service.get("/api/v3/movie", {"term": "secret-search"})

    assert "radarr returned HTTP 503" in caplog.text
    assert "secret-search" not in caplog.text
    assert "SECRETKEY123" not in caplog.text
