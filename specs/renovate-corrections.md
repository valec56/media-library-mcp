# Audit Renovate — images Docker

**Statut : A1, A2 et A3 appliquées localement.** Les modifications de `renovate.json`, `README.md`, `requirements.in` et `requirements.txt` sont locales et non commitées ni poussées. Aucun changement du Dockerfile ou des workflows n’a été appliqué. Aucune PR, aucun commit, aucune publication et aucun déploiement n’ont été effectués dans le cadre de cet audit.

**Branche auditée :** `feature/audit-renovate` (`ae2dc30`). La branche est en retard d’un merge sur `origin/main` (`39431a2`) ; les divergences de versions signalées ci-dessous le précisent.

## Inventaire et couverture Renovate

Aucun fichier Compose, `DOCKER_MODS`, script de tâches ou définition de stack supplémentaire n’a été trouvé. Les références suivantes ont été inventorées.

| Fichier | Référence actuelle | Manager / datasource | Constat de couverture |
| --- | --- | --- | --- |
| `Dockerfile:1` | `public.ecr.aws/docker/library/python:3.15.3-slim@sha256:b70a7fb3e60ceaf202ec9643be7d05cfddd334840ec58c54cda64242d743e41d` | `dockerfile` / `docker` | Extraction native confirmée par le dry-run. La mise à jour du digest était bloquée par l’âge minimal ; la règle A1 a été appliquée localement. |
| `.github/workflows/ci.yml:17`, `.github/workflows/publish.yml:23` | `actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1` | `github-actions` / `github-tags` | Extraction native avec version en commentaire et SHA. Version et SHA vérifiés via l’API GitHub : concordants. |
| `.github/workflows/ci.yml:22` | `actions/setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0 # v7.1.0` | `github-actions` / `github-tags` | Extraction native ; action et SHA vérifiés via l’API GitHub. L’entrée `python-version: "3.15"` est une mineure flottante, cohérente avec Python 3.15.3 du Dockerfile. |
| `.github/workflows/publish.yml:42` | `aquasecurity/trivy-action@ed142fd0673e97e23eac54620cfb913e5ce36c25 # v0.36.0` | `github-actions` / `github-tags` | Extraction native ; version et SHA vérifiés via l’API GitHub : concordants. |
| `.github/workflows/publish.yml:50` | `docker/login-action@8aa5831fb8d48d8f76594c7ddde61ae58019f550 # v4.8.0` | `github-actions` / `github-tags` | Extraction native ; version et SHA vérifiés via l’API GitHub : concordants. |
| `.github/workflows/publish.yml:64` | `actions/attest-build-provenance@4d101475d8b20a2381f78447822ac1eab6504dd8 # v4.2.2` | `github-actions` / `github-tags` | Extraction native ; version et SHA vérifiés via l’API GitHub : concordants. |
| `.github/workflows/ci.yml:14`, `.github/workflows/publish.yml:17` | `runs-on: ubuntu-latest` | `github-actions` / `github-runners` | Extraction comme runner, mais `latest` est skipped en `invalid-version`. Ce n’est pas une image Docker ; aucun changement proposé. |
| `.github/workflows/publish.yml:20,35-38,59` | `IMAGE: ghcr.io/${{ github.repository }}`, tags `$VERSION` et `sha-${GITHUB_SHA:0:7}` | Aucun manager source applicable | Ce sont des tags de l’image produite par le workflow, pas des références d’image source à mettre à jour par Renovate. |
| `README.md:58,61-64` | `media-library-mcp:dev`, `ghcr.io/valec56/media-library-mcp:<version>` | Exemples documentaires | Références d’exemple, pas de dépendance à suivre. |
| `Dockerfile:10-13` | `apt-get update && apt-get upgrade -y --no-install-recommends` | Pas de version de paquet explicite extraite | Correctifs Debian appliqués au build ; aucune référence de version à suivre par Renovate. Ne pas remplacer cela par une mise à jour Docker automatique sans décision séparée. |
| `requirements.txt`, utilisé par `Dockerfile:16-18` | Dépendances Python épinglées avec hashes | `pip_requirements` / `pypi`; `pip-compile` pour le lockfile | 30 dépendances extraites par `pip_requirements` ; après A2, le manager `pip-compile` reconstruit le graphe `requirements.in --> requirements.txt` (voir A2 et A3). |

Les presets `docker:pinDigests` et `helpers:pinGitHubActionDigests` sont déjà présents. Les managers natifs suffisent pour les références statiques ; aucun manager regex n’est proposé.

## Anomalies et corrections

### A1 — Le digest de la base ECR Public était bloqué

- **Fichiers :** `Dockerfile:1`, `renovate.json`.
- **Référence actuelle :** `public.ecr.aws/docker/library/python:3.15.3-slim` avec le digest `sha256:b70a7fb3e60ceaf202ec9643be7d05cfddd334840ec58c54cda64242d743e41d`.
- **Problème de suivi :** Renovate extrait bien l’image et trouve une mise à jour de digest, mais le dry-run initial la marquait `pendingChecks: true` avec `minimumReleaseAgeBehaviour: timestamp-required`. ECR Public ne fournit pas le timestamp de release nécessaire à cette vérification. Le dry-run ne propose pas de nouveau tag : `newValue` reste `3.15.3-slim`.
- **Source / vérification :** dry-run Renovate 45.55.1 sur copie temporaire ; requête Registry API ECR Public pour `3.15.3-slim` : HTTP 200 et digest courant `sha256:0f67aa500f18586fe4e9bb124c4431661e28e5254fddab76027fc8b8fc751b8a`. Aucun tag plus récent n’a été validé ; ne pas inventer de tag.
- **Correction appliquée localement (non commitée) :** la règle ciblée a été ajoutée à `packageRules`, en conservant les autres règles :

  ```json
  {
    "matchDatasources": ["docker"],
    "matchPackageNames": ["public.ecr.aws/docker/library/python"],
    "minimumReleaseAge": null
  }
  ```

  La variante avec `minimumReleaseAge: null` a été acceptée par `renovate-config-validator` et le dry-run sur copie temporaire. Après application locale, le validateur et le dry-run sur une copie de la configuration modifiée confirment la suppression du blocage `pendingChecks` du digest et l’absence d’avertissement de timestamp. Le tag `3.15.3-slim` est conservé. Le compromis retenu est la désactivation de l’âge minimal uniquement pour cette image ECR ; le pin par digest est conservé.
- **Impacts :** une PR de digest pourra être créée sans attendre un timestamp inexistant. Aucun changement de tag, de version Python ou de base OS n’est proposé. Un futur changement de majeure Python ou de suffixe OS (`-bookworm`, `-trixie`, etc.) devra être validé séparément.
- **Statut :** **approuvée et appliquée localement, non commitée**.

### A2 — Le header `uv` était incompatible avec le manager `pip-compile`

- **Fichiers :** `requirements.txt:1-2`, `README.md:72` ; effet sur le lockfile utilisé par `Dockerfile`.
- **Commande initiale :** `uv pip compile requirements.in --generate-hashes --python-version 3.15 --universal -o requirements.txt`.
- **Problème de suivi :** Renovate 45.55.1 extrayait la commande mais n’acceptait pas les arguments séparés pour les options qui attendent une valeur, notamment `--python-version 3.15` et `-o requirements.txt`. Le dry-run initial signalait `pip-compile error` et ne construisait pas le graphe `requirements.in --> requirements.txt`. Les dépendances étaient extraites par `pip_requirements`, mais la régénération du lockfile n’était pas fiable.
- **Correction appliquée localement (non commitée) :** la commande a été documentée et exécutée avec des options au format `=` :

  ```sh
  uv pip compile requirements.in --generate-hashes --python-version=3.15 --universal --output-file=requirements.txt
  ```

  La commande dans `README.md` a été mise à jour et `requirements.txt` a été régénéré avec `uv`.
- **Source / vérification :** la commande a été exécutée avec succès dans le repository pour régénérer le lockfile. Le dry-run après correction ne signale plus `pip-compile error` et reconstruit le graphe `requirements.in --> requirements.txt`.
- **Impacts :** la syntaxe elle-même ne change pas les versions ; A3 aligne séparément les pins directs. Le diff du lockfile a été relu : seul l’en-tête et `mcp`/`mcp-types` changent par rapport à `HEAD`, et le résultat correspond à `origin/main` hormis l’en-tête.
- **Statut :** **approuvée et appliquée localement, non commitée**.

### A3 — Les pins directs de `requirements.in` divergeaient du lockfile

- **Fichiers :** `requirements.in`, `requirements.txt` ; point connexe à l’image Python.
- **Constat avant correction :** sur `origin/main`, `requirements.in` contenait `mcp==2.3.0` et `uvicorn==0.38.0`, alors que le lockfile contenait `mcp==2.4.1` et `uvicorn==0.58.0`. Sur la branche d’audit, `uvicorn` présentait déjà la même divergence. Les PR Renovate avaient modifié le lockfile sans aligner ces pins directs exacts.
- **Problème :** une régénération depuis `requirements.in` peut rétrograder les versions ou faire échouer la résolution au lieu de préserver les versions déjà validées. Corriger A2 sans A3 peut donc produire un diff inattendu.
- **Correction appliquée localement (non commitée) :** les pins sources ont été alignés sur les versions déjà présentes dans le lockfile relu (`mcp==2.4.1`, `uvicorn==0.58.0`), puis le lockfile a été régénéré avec la commande de A2.
- **Statut :** **point connexe approuvé et appliqué localement, non commité**.

## Points sans correction proposée

### Actions GitHub — revu, aucune correction

- Les versions courantes sont `actions/checkout` v7.0.1, `actions/setup-python` v7.1.0, `aquasecurity/trivy-action` v0.36.0, `docker/login-action` v4.8.0 et `actions/attest-build-provenance` v4.2.2. Les releases/tags GitHub consultés ne montrent pas de version plus récente pour ces références.
- Les cinq SHA épinglés dans les workflows correspondent aux commits des tags via `gh api repos/<repo>/commits/<tag>`. Aucune mise à jour d’action n’est proposée.
- `actions/setup-python` avec `python-version: "3.15"` conserve une mineure flottante. La release stable Python 3.15.3 est disponible et correspond à la version 3.15.3 du Dockerfile ; il n’y a pas de divergence à corriger. Épingler une version exacte serait une décision de reproductibilité CI distincte.

### `ubuntu-latest` — choix CI, hors images Docker

- `ubuntu-latest` est un label de runner mutable, pas une image Docker. Renovate l’extrait comme runner mais le skip en `invalid-version` ; ce comportement est attendu pour ce label.
- Aucun tag de runner n’est proposé. Garder `ubuntu-latest` ou le remplacer par un label fixe est une décision de politique CI à valider séparément, pas une correction Renovate Docker.

### Tags GHCR et exemples README — non applicables

- Les tags `ghcr.io/${{ github.repository }}:$VERSION` et `sha-${GITHUB_SHA:0:7}` sont produits par le workflow ; ce ne sont pas des références d’image source à faire suivre par Renovate.
- `media-library-mcp:dev` et `ghcr.io/valec56/media-library-mcp:<version>` dans le README sont des exemples documentaires, pas des dépendances à mettre à jour.

### Changements majeurs et migrations

- Aucun changement majeur, migration de base de données ou changement de base OS n’est proposé dans cet audit.

## Contrôles réalisés pendant l’audit

- Dry-run Renovate local sur copie temporaire : exécution terminée avec code 0, extraction `dockerfile` et `github-actions` confirmée ; avertissements `pip-compile` et token GitHub documentés ci-dessus. Aucune PR créée.
- Tests des variantes A1 (`minimumReleaseAge: null`) et A2 uniquement sur copies temporaires ; la variante A1 a aussi passé `renovate-config-validator`. Le repository réel n’a pas été modifié par ces tests.
- Vérification du manifest ECR Public du tag courant et de son digest via l’API Registry.
- Exécution réussie de la commande `uv` proposée avec une sortie temporaire.
- Après application locale de A1 : JSON et `renovate-config-validator` réussis ; dry-run sur copie de la configuration modifiée terminé avec code 0, sans `pendingChecks` ni avertissement de timestamp pour le digest ECR. L’avertissement token GitHub reste lié au dry-run local sans token.
- A2/A3 appliqués localement : la commande `uv` a régénéré `requirements.txt` ; le diff est limité à l’en-tête et à `mcp`/`mcp-types`, sans autre mise à jour de paquet.
- Installation avec `--require-hashes` sous Python 3.15.3 et exécution de pytest : 9 tests réussis.
- Dry-run Renovate après A2/A3 : code 0, aucune erreur `pip-compile`, graphe `requirements.in --> requirements.txt` reconstruit ; seul l’avertissement token GitHub reste.
- JSON, `renovate-config-validator` et `git diff --check` : réussis après les modifications.
- Vérification en lecture seule de l’API GitHub : tags/releases des cinq actions consultés, SHA des tags comparés aux SHA des workflows, et releases `actions/python-versions` consultées pour Python 3.15.3.
