# Plan d'implémentation : Statut de lecture & Continue Watching

**Branche :** `feature/watch-status-continue-watching`
**Date :** 2026-12-29

---

## Vue d'ensemble

Ajout de trois fonctionnalités au MCP Media Library :

1. **Date de création / disponibilité** dans la bibliothèque (Radarr, Sonarr, Jellyfin)
2. **Statut de lecture** (tous / vus / non vus) via Jellyfin, pour un utilisateur donné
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

### Contrat

- Le statut de lecture est exclusivement fourni par Jellyfin. Ne pas tenter de le joindre aux listes Radarr/Sonarr et ne pas ajouter de filtre de lecture à `list_movies` ou `list_series`.
- Les outils Jellyfin acceptent le **nom d'utilisateur Jellyfin** comme paramètre. L'agent demande ce nom à l'utilisateur quand il a besoin d'un statut personnel ou de Continue Watching, puis le transmet à l'outil.
- `search_jellyfin` accepte un filtre `played_status` avec les valeurs `all` (défaut), `played` et `unplayed`. Les valeurs `played`/`unplayed` exigent un nom d'utilisateur.
- Si `search_jellyfin` reçoit un nom d'utilisateur avec `played_status="all"`, chaque résultat expose son statut `played`. Sans nom d'utilisateur, ce champ vaut `null` (inconnu), jamais `false`.
- `get_continue_watching` exige un nom d'utilisateur.

### Résolution du nom d'utilisateur

```python
def jellyfin_user_id(username: str) -> str:
    """Resolve an exact Jellyfin username to its ID or raise a clear error."""
    requested = normalized(username)
    if not requested:
        raise ValueError("A Jellyfin username is required for watch status.")
    users = JELLYFIN.get("/Users")
    matches = [user for user in users if normalized(user.get("Name")) == requested]
    if not matches:
        raise ValueError("No Jellyfin user matches the supplied username.")
    if len(matches) > 1:
        raise ValueError("The Jellyfin username is ambiguous; use an exact unique username.")
    return matches[0]["Id"]
```

La résolution est insensible à la casse mais exige une égalité complète du nom. Ne pas mettre en cache le résultat dans cette version : les outils peuvent être appelés pour différents utilisateurs. Une panne API doit remonter comme erreur de service (ne pas la convertir en « utilisateur inconnu »).

### Modifications

#### `search_jellyfin`

Ajouter `username: str = ""` et `played_status: str = "all"` à la signature. Résoudre l'utilisateur lorsque `username` est fourni. Pour `played_status` différent de `all`, envoyer `Filters=IsPlayed` ou `Filters=IsUnplayed` sur la requête utilisateur `/Users/{userId}/Items`, en conservant les paramètres de recherche existants. Pour `all` avec un utilisateur, utiliser également la route utilisateur afin que `UserData` corresponde à la personne demandée. Sans utilisateur, conserver `/Items` et retourner `played: null`.

Le mapping doit rendre explicite l'absence de données utilisateur :

```python
"played": (item.get("UserData") or {}).get("Played") if username else None,
```

Valider `played_status` avant tout appel réseau. Les valeurs admises sont `all`, `played`, `unplayed` (après `normalized`).

Il n'y a pas de variable `JELLYFIN_USER_ID` : le nom d'utilisateur est fourni à l'exécution par l'agent, selon la demande de l'utilisateur final.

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
    username: str,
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
def get_continue_watching(username: str, media_type: str = "all", limit: int = 20) -> str:
    """List media currently being watched (Continue Watching in Jellyfin)."""
    user_id = jellyfin_user_id(username)

    item_types = {"movie": "Movie", "series": "Episode", "all": "Movie,Episode"}
    selected_type = normalized(media_type)
    if selected_type not in item_types:
        raise ValueError("media_type must be 'all', 'movie', or 'series'.")

    result = JELLYFIN.get(f"/Users/{user_id}/Items", {
        "Filters": "IsResumable",
        "IncludeItemTypes": item_types[selected_type],
        "Recursive": "true",
        "Limit": limit_value(limit),
        "Fields": "Overview,Genres,ProductionYear,DateCreated,SeriesName,ParentIndexNumber,IndexNumber,RunTimeTicks",
    })

    items = [
        {
            "title": item.get("Name"),
            "type": item.get("Type"),
            "jellyfin_id": item.get("Id"),
            "watch_url": watch_url(item.get("Id")),
            "played_percentage": (item.get("UserData", {}).get("PlayedPercentage", 0)),
            "series_name": item.get("SeriesName"),
            "season_number": item.get("ParentIndexNumber"),
            "episode_number": item.get("IndexNumber"),
            "playback_position_ticks": (item.get("UserData") or {}).get("PlaybackPositionTicks", 0),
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
    """Vérifie les modes all/played/unplayed et le contexte utilisateur."""
    pass
```

Ajouter aussi des cas pour : nom absent/inconnu, erreurs Jellyfin propagées, `UserData` absent (`played: null`), statut invalide sans requête réseau, recherche de tous/vus/non vus, Continue Watching vide, pagination/limite et métadonnées d'épisode. Vérifier que Radarr/Sonarr ne reçoivent aucun paramètre ni enrichissement de statut de lecture.

---

## Ordre d'implémentation recommandé

| Ordre | Phase | Complexité | Temps estimé |
|-------|-------|------------|--------------|
| 1 | Phase 1 — Dates | Facile | 15 min |
| 2 | Phase 2 — Statut de lecture et résolution utilisateur | Moyen | 40 min |
| 3 | Phase 3 — Continue Watching | Moyen | 30 min |
| 4 | Phase 4 — Tests et README | — | 40 min |

---

## Notes techniques

- **Radarr/Sonarr** ne gèrent pas le statut de lecture : il reste une capacité Jellyfin, accessible via `search_jellyfin` et `get_continue_watching`.
- Le nom demandé à l'utilisateur final sert à sélectionner le profil Jellyfin dont les données `UserData` sont lues.
- L'API Jellyfin `/Users/{userId}/Items` avec `Filters=IsResumable` retourne les médias en cours de lecture ; inclure les données de reprise et les informations de série/épisode nécessaires à une réponse exploitable.
- Mettre à jour le README : paramètres des outils, sens des filtres, nom d'utilisateur requis pour les filtres personnels et Continue Watching, absence de statut (`null`) sans utilisateur. Aucune nouvelle variable d'environnement n'est nécessaire.
