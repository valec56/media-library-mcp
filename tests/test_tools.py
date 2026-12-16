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
