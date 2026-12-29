# Plan d'implémentation : Statut de lecture & Continue Watching

**Branche :** `feature/watch-status-continue-watching`
**Date :** 2025-01-27

---

## Vue d'ensemble

Ajout de trois fonctionnalités au MCP Media Library :

1. **Date de création / disponibilité** dans la bibliothèque (Radarr, Sonarr, Jellyfin)
2. **Statut de lecture** (vu / non vu) via Jellyfin
3. **Continue Watching** — liste des médias en cours de lecture

---

## Phase 1 : Date de création / disponibilité

### Fichiers à modifier
- `server.py`

### Changements

| Service | Outil | Champ API | Action |
|---------|-------|-----------|--------|
| Radarr | `list_movies` | `added` | Ajouter `"added"` dans `movie_summary()` |
| Sonarr | `list_series` | `added` | Ajouter `"added"` dans `series_summary()` |
| Jellyfin | `search_jellyfin` | `DateCreated` | Déjà demandé, ajouter `"date_created"` dans le mapping |

### Lignes à modifier

**`movie_summary()`** (vers ligne 125) :
```python
def movie_summary(item: dict[str, Any]) -> dict[str, Any]:
    return {
        **common_summary(item),
        "available": bool(item.get("hasFile")),
        "added": item.get("added"),  # NOUVEAU
    }
```

**`series_summary()`** (vers ligne 132) :
```python
def series_summary(item: dict[str, Any]) -> dict[str, Any]:
    statistics = item.get("statistics") or {}
    return {
        **common_summary(item),
        "available_episodes": statistics.get("episodeFileCount", 0),
        "total_episodes": statistics.get("totalEpisodeCount", 0),
        "added": item.get("added"),  # NOUVEAU
    }
```

**Mapping `search_jellyfin`** (vers ligne 200) :
```python
items = [
    {
        "title": item.get("Name"),
        "year": item.get("ProductionYear"),
        "type": item.get("Type"),
        "overview": item.get("Overview"),
        "genres": item.get("Genres", []),
        "jellyfin_id": item.get("Id"),
        "watch_url": watch_url(item.get("Id")),
        "date_created": item.get("DateCreated"),  # NOUVEAU
    }
    for item in result.get("Items", [])
]
```

---

## Phase 2 : Statut de lecture (vu / non vu)

### Prérequis
- Nouvelle variable d'environnement : `JELLYFIN_USER_ID` (optionnel)

### Nouvelle fonction helper

```python
@lru_cache(maxsize=1)
def jellyfin_user_id() -> str | None:
    """Return the configured Jellyfin user ID, or None if not set."""
    user_id = os.environ.get("JELLYFIN_USER_ID", "").strip()
    if not user_id:
        return None
    # Validate the user exists
    try:
        users = JELLYFIN.get("/Users")
        for user in users:
            if user.get("Id") == user_id:
                return user_id
    except RuntimeError:
        pass
    return None
```

### Modifications

#### 2a. `list_movies` / `list_series`

Ajouter un paramètre optionnel `include_played: bool = False` :

```python
@mcp.tool()
def list_movies(
    query: str = "",
    limit: int = 20,
    offset: int = 0,
    only_available: bool = False,
    include_played: bool = False,
) -> str:
    """List Radarr movies, optionally filtered by title, availability, and watch status."""
    # ... existing logic ...
    # If include_played, fetch played item IDs from Jellyfin and enrich results
```

#### 2b. `search_jellyfin`

Ajouter le champ `played` dans le mapping :

```python
"played": item.get("UserData", {}).get("Played", False),  # NOUVEAU
```

### Nouvelle variable d'environnement

```
JELLYFIN_USER_ID=xxx  # Optionnel, active les infos de lecture
```

---

## Phase 3 : Continue Watching

### Nouvel outil MCP : `get_continue_watching`

### API Jellyfin utilisée

```
GET /Users/{userId}/Items?Filters=IsResumable&IncludeItemTypes=Movie,Episode&Recursive=true
```

### Signature

```python
@mcp.tool()
def get_continue_watching(
    media_type: str = "all",  # "all", "movie", "series"
    limit: int = 20,
) -> str:
    """List media currently being watched (Continue Watching in Jellyfin)."""
```

### Réponse attendue

```json
{
  "total": 5,
  "items": [
    {
      "title": "Film en cours",
      "type": "Movie",
      "jellyfin_id": "abc123",
      "watch_url": "https://jellyfin.example.com/web/index.html#!/details?id=abc123",
      "played_percentage": 45.2
    }
  ]
}
```

### Implémentation

```python
@mcp.tool()
def get_continue_watching(media_type: str = "all", limit: int = 20) -> str:
    """List media currently being watched (Continue Watching in Jellyfin)."""
    user_id = jellyfin_user_id()
    if not user_id:
        raise ValueError("JELLYFIN_USER_ID must be configured to use continue watching.")

    item_types = {"movie": "Movie", "series": "Episode", "all": "Movie,Episode"}
    selected_type = normalized(media_type)
    if selected_type not in item_types:
        raise ValueError("media_type must be 'all', 'movie', or 'series'.")

    result = JELLYFIN.get(f"/Users/{user_id}/Items", {
        "Filters": "IsResumable",
        "IncludeItemTypes": item_types[selected_type],
        "Recursive": "true",
        "Limit": limit_value(limit),
        "Fields": "Overview,Genres,ProductionYear,DateCreated",
    })

    items = [
        {
            "title": item.get("Name"),
            "type": item.get("Type"),
            "jellyfin_id": item.get("Id"),
            "watch_url": watch_url(item.get("Id")),
            "played_percentage": (item.get("UserData", {}).get("PlayedPercentage", 0)),
        }
        for item in result.get("Items", [])
    ]
    return json.dumps(
        {"total": result.get("TotalRecordCount", len(items)), "items": items},
        ensure_ascii=False, indent=2,
    )
```

---

## Phase 4 : Tests

### Fichier : `tests/test_tools.py`

Nouveaux tests à ajouter :

```python
def test_list_movies_includes_added_date(monkeypatch):
    """Vérifie que la date d'ajout est retournée par list_movies."""
    pass

def test_list_series_includes_added_date(monkeypatch):
    """Vérifie que la date d'ajout est retournée par list_series."""
    pass

def test_search_jellyfin_includes_date_created(monkeypatch):
    """Vérifie que DateCreated est retourné par search_jellyfin."""
    pass

def test_get_continue_watching(monkeypatch):
    """Vérifie le fonctionnement de get_continue_watching."""
    pass

def test_played_status_filtering(monkeypatch):
    """Vérifie le filtrage par statut de lecture."""
    pass
```

---

## Ordre d'implémentation recommandé

| Ordre | Phase | Complexité | Temps estimé |
|-------|-------|------------|--------------|
| 1 | Phase 1 — Dates | Facile | 15 min |
| 2 | Phase 3 — Continue Watching | Moyen | 30 min |
| 3 | Phase 2 — Statut de lecture | Complexe | 45 min |
| 4 | Phase 4 — Tests | — | 30 min |

---

## Notes techniques

- **Radarr/Sonarr** ne gèrent pas le statut de lecture — c'est Jellyfin qui le fait
- Le statut "vu" doit être joint entre Radarr/Sonarr (pour la liste) et Jellyfin (pour l'info `Played`)
- `JELLYFIN_USER_ID` est optionnel : si non configuré, les fonctionnalités de lecture sont désactivées
- L'API Jellyfin `/Users/{userId}/Items` avec `Filters=IsResumable` retourne les médias en cours de lecture
