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
from starlette.testclient import TestClient

from server import app

client = TestClient(app, base_url="https://mcp.example.test")


def test_health_is_public():
    assert client.get("/health").status_code == 200


@pytest.mark.parametrize("header", [None, "Bearer", "Bearer wrong", "Basic " + "t" * 32, "Bearer é"])
def test_rejects_bad_credentials(header):
    headers = {"Authorization": header.encode("latin-1")} if header else {}
    assert client.post("/mcp", headers=headers).status_code == 401


def test_valid_token_passes_auth():
    with TestClient(app, base_url="https://mcp.example.test") as running:  # runs lifespan
        response = running.post("/mcp", headers={"Authorization": "Bearer " + "t" * 32})
    assert response.status_code != 401
