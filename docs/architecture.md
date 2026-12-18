# Architecture

## 1. Composants

| Conteneur | Rôle | Exposé |
|---|---|---|
| `pipeline` | Ingestion, qualité, chargement, indicateurs (s'exécute puis s'arrête) | Non |
| `db` | PostgreSQL : points, rejets, rapports de qualité, indicateurs | Non |
| `api` | API REST FastAPI, en lecture seule | Non |
| `gateway` | NGINX : point d'entrée unique et routage | Oui, port 8080 |

![Architecture](architecture.png)

## 2. Flux de données

```text
NOAA (.csv.zst) → ingestion   → data/raw         fichier brut + journal (date, URL, SHA-256)
                → qualité     → data/processed   Parquet : lignes valides et rejets
                              → data/reports     rapport de qualité JSON
                → chargement  → PostgreSQL
                → indicateurs → table vessel_stats

Client → NGINX :8080 → /api/* → FastAPI → PostgreSQL
```

Ordre de démarrage : `db`, puis `pipeline` et `api`, puis `gateway`, grâce aux health checks.

## 3. Outils

| Composant | Outil |
|---|---|
| Ingestion | Python, Requests |
| Traitement | Pandas (lecture par blocs) |
| Format intermédiaire | Parquet |
| Stockage | PostgreSQL 16 |
| API | FastAPI, Uvicorn |
| Passerelle | NGINX |
| Conteneurisation | Docker, Docker Compose |
| CI/CD | GitHub Actions, Ruff, pytest, GitHub Container Registry |

## 4. Gouvernance des données

| Élément | Mise en œuvre |
|---|---|
| Dictionnaire de données | [data_dictionary.md](data_dictionary.md) |
| Règles de qualité | [data_quality_rules.md](data_quality_rules.md) |
| Lignage | Colonne `source_file` sur chaque ligne |
| Traçabilité | Journal d'ingestion, rejets conservés avec leur motif, version des règles |

## 5. Définitions des indicateurs

| Indicateur | Définition |
|---|---|
| En mouvement | Vitesse ≥ 0,5 nœud |
| À quai | Immobile et statut différent de « au mouillage » |
| Au mouillage | Immobile et statut « au mouillage » |
| Non observé | Plus de 15 min entre deux points |
| Distance | Haversine, en milles nautiques, hors segments non observés et sauts de plus de 50 nœuds |
| Validité | Lignes valides ÷ lignes de la zone avant nettoyage |
