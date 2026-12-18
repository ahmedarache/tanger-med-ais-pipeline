# Pipeline de données AIS : prototype pour tableaux de bord maritimes

![CI/CD](https://github.com/ahmedarache/tanger-med-ais-pipeline/actions/workflows/ci.yml/badge.svg)

> Les données viennent de la source publique NOAA Marine Cadastre (eaux
> américaines). La zone d'étude est le port de Los Angeles / Long Beach. Les résultats illustrent la
> méthode ; ils ne représentent pas l'activité de Tanger Med.

## Ce que fait le projet

1. **Ingestion** : télécharge automatiquement le fichier AIS d'une journée 2025 (`.csv.zst`), vérifie sa
   signature et trace l'opération (date, URL, taille, empreinte SHA-256).
2. **Transformation** : filtre la zone d'étude, applique des règles de qualité documentées, garde chaque
   rejet avec son motif, classe les navires par catégorie.
3. **Stockage** : charge les points valides, les rejets, le rapport de qualité et les indicateurs dans
   PostgreSQL, de façon idempotente.
4. **Exposition** : un script calcule les indicateurs, et une API REST les expose derrière une passerelle
   NGINX.

Tout tourne dans des conteneurs lancés par une seule commande, et un pipeline CI/CD teste, valide de bout
en bout et publie les images.

## Démarrage rapide

Prérequis : Docker et Docker Compose v2.

```bash
git clone https://github.com/ahmedarache/tanger-med-ais-pipeline.git
cd tanger-med-ais-pipeline
cp .env.example .env          # PowerShell : Copy-Item .env.example .env
docker compose up --build
```

Le conteneur `pipeline` télécharge la journée du 1er janvier 2025 (environ 190 Mo), la traite, la charge,
puis s'arrête avec le code 0. La base, l'API et la passerelle restent actives.

| Adresse | Contenu |
|---|---|
| http://localhost:8080/api/docs | Documentation interactive de l'API |
| http://localhost:8080/api/statistics | Résumé statistique demandé |
| http://localhost:8080/api/quality | Rapport de qualité |
| http://localhost:8080/health | État de la passerelle |

Commandes utiles :

```bash
docker compose ps                      # état et health checks des services
docker compose logs -f pipeline        # journaux d'un service
docker compose run --rm pipeline       # relancer le pipeline (idempotent)
docker compose down                    # arrêter (ajouter -v pour supprimer la base)
```

Pour traiter d'autres journées, modifiez `PIPELINE_DATES` dans `.env` (exemple :
`2025-01-01,2025-01-02`).

## Architecture

```mermaid
flowchart LR
    NOAA[("NOAA Marine Cadastre<br/>ais-AAAA-MM-JJ.csv.zst")]

    subgraph PIPE ["Conteneur pipeline (traitement par lots)"]
        ING["Ingestion<br/>downloader.py"] --> CLEAN["Qualité et transformation<br/>cleaning.py"]
        CLEAN --> LOAD["Chargement<br/>load.py"]
        LOAD --> KPI["Indicateurs<br/>analytics.py"]
    end

    NOAA -->|HTTPS| ING
    ING -.->|"fichier brut + journal"| FS[("./data<br/>raw, processed, reports")]
    CLEAN -.->|"Parquet + rapport JSON"| FS
    LOAD --> DB[("PostgreSQL<br/>conteneur db")]
    KPI --> DB
    API["API FastAPI<br/>conteneur api"] -->|"lecture seule"| DB
    GW["NGINX<br/>conteneur gateway, port 8080"] -->|"/api/*"| API
    CLIENT["Client<br/>navigateur, dashboard, curl"] -->|HTTP| GW
```

Seule la passerelle est exposée. La base et l'API ne sont joignables que sur le réseau interne Docker.
Les choix techniques, les alternatives et les limites sont détaillés dans
[docs/architecture.md](docs/architecture.md).

## API

| Route | Rôle |
|---|---|
| `GET /api/health` | État de l'API et de la base |
| `GET /api/statistics` | Validité, temps à quai, en mouvement et au mouillage, top 5 distance, points par navire |
| `GET /api/quality` | Rapports de qualité : rejets par motif, signalements |
| `GET /api/quality/rejects?motif=` | Lignes rejetées, pour l'audit |
| `GET /api/vessels?categorie=` | Indicateurs par navire |
| `GET /api/vessels/{mmsi}` | Indicateurs d'un navire |
| `GET /api/vessels/{mmsi}/positions` | Trajectoire d'un navire |
| `GET /api/top-vessels?n=` | Classement par distance |

Les paramètres sont validés (MMSI à 9 chiffres, catégorie dans une liste, pagination bornée). Une requête
invalide reçoit une erreur 422.

## Qualité des données

La démarche suit cinq étapes : **observer** (profilage du fichier brut), **identifier** les anomalies,
**définir** des règles justifiées par des mesures, **transformer**, puis **tracer** chaque rejet.
Les règles sont décrites dans [docs/data_quality_rules.md](docs/data_quality_rules.md), et les tables dans
[docs/data_dictionary.md](docs/data_dictionary.md).

Résultats pour le 1er janvier 2025, zone Los Angeles / Long Beach :

| Mesure | Valeur |
|---|---|
| Lignes évaluées | 133 329 |
| Lignes valides | 132 685 (**99,52 %**) |
| Rejets | 592 MMSI hors navires, 31 doublons exacts, 13 vitesses absentes, 8 doublons contradictoires |
| Signalements conservés | 67 941 statuts absents (structurels en classe B), 791 statuts incohérents |

## Indicateurs (navires commerciaux, 1er janvier 2025)

Périmètre : 110 navires commerciaux (cargos, tankers, navires à passagers, remorqueurs).

| Indicateur | Valeur |
|---|---|
| Temps total à quai | 1 304,3 h |
| Temps total en mouvement | 161,0 h |
| Temps total au mouillage | 370,1 h |
| Points par navire | min 17, médiane 450,5, max 1 236 |
| Top 5 distance (dans la zone) | PETER MAC 71,4 NM, LA ESPADA 57,1, TRIUMPHANT 46,3, DELTA AUDREY 46,2, MASTER 45,2 |

Les distances ne sont mesurées qu'à l'intérieur de la zone d'étude. Les navires qui font des allers-retours
locaux (vedettes, remorqueurs) dominent donc le classement, et les grands navires ne font que traverser.

## Tests et CI/CD

```bash
pip install -r ingestion/requirements.txt -r processing/requirements.txt pytest ruff
ruff check .
python -m pytest -v tests
```

Le workflow GitHub Actions ([.github/workflows/ci.yml](.github/workflows/ci.yml)) enchaîne trois étapes :

1. **Lint et tests unitaires** : règles de qualité et calculs testés sur des données fabriquées.
2. **Test de bout en bout** : `docker compose` complet, téléchargement réel depuis NOAA, puis requêtes de
   contrôle via la passerelle.
3. **Publication** (branche `main` seulement) : images de l'API et du pipeline publiées sur GitHub
   Container Registry, étiquetées par le commit.

## Structure du dépôt

```text
.
├── ingestion/            téléchargement et traçabilité de la source
├── processing/           qualité, chargement, indicateurs, enchaînement du pipeline
├── api/                  API REST FastAPI
├── gateway/              configuration NGINX
├── database/             schéma PostgreSQL
├── tests/                tests unitaires
├── exploration/          scripts de profilage et carte des arrêts (démarche)
├── docs/                 règles de qualité, dictionnaire de données, architecture
├── .github/workflows/    CI/CD
├── docker-compose.yml
└── .env.example
```

## Limites principales

- Prototype sur une journée et une zone ; données américaines, pas Tanger Med.
- Le temps à quai combine immobilité et statut déclaré. Un navire au mouillage dont le statut n'est pas à
  jour est compté à quai.
- Les secrets sont dans un fichier `.env` local ; en production, il faudrait un gestionnaire de secrets.
- Bonus réalisés : health checks et journaux consultables par service. Non réalisés : orchestration
  Prefect, dashboard, métriques.

La liste complète des limites et des évolutions pour la production se trouve dans
[docs/architecture.md](docs/architecture.md).# Pipeline de données AIS : prototype pour tableaux de bord maritimes

![CI/CD](https://github.com/ahmedarache/tanger-med-ais-pipeline/actions/workflows/ci.yml/badge.svg)

> **Exercice technique.** Les données viennent de la source publique NOAA Marine Cadastre (eaux
> américaines). La zone d'étude est le port de Los Angeles / Long Beach. Les résultats illustrent la
> méthode ; ils ne représentent pas l'activité de Tanger Med.

## Ce que fait le projet

1. **Ingestion** : télécharge automatiquement le fichier AIS d'une journée 2025 (`.csv.zst`), vérifie sa
   signature et trace l'opération (date, URL, taille, empreinte SHA-256).
2. **Transformation** : filtre la zone d'étude, applique des règles de qualité documentées, garde chaque
   rejet avec son motif, classe les navires par catégorie.
3. **Stockage** : charge les points valides, les rejets, le rapport de qualité et les indicateurs dans
   PostgreSQL, de façon idempotente.
4. **Exposition** : un script calcule les indicateurs, et une API REST les expose derrière une passerelle
   NGINX.

Tout tourne dans des conteneurs lancés par une seule commande, et un pipeline CI/CD teste, valide de bout
en bout et publie les images.

## Démarrage rapide

Prérequis : Docker et Docker Compose v2.

```bash
git clone https://github.com/ahmedarache/tanger-med-ais-pipeline.git
cd tanger-med-ais-pipeline
cp .env.example .env          # PowerShell : Copy-Item .env.example .env
docker compose up --build
```

Le conteneur `pipeline` télécharge la journée du 1er janvier 2025 (environ 190 Mo), la traite, la charge,
puis s'arrête avec le code 0. La base, l'API et la passerelle restent actives.

| Adresse | Contenu |
|---|---|
| http://localhost:8080/api/docs | Documentation interactive de l'API |
| http://localhost:8080/api/statistics | Résumé statistique demandé |
| http://localhost:8080/api/quality | Rapport de qualité |
| http://localhost:8080/health | État de la passerelle |

Commandes utiles :

```bash
docker compose ps                      # état et health checks des services
docker compose logs -f pipeline        # journaux d'un service
docker compose run --rm pipeline       # relancer le pipeline (idempotent)
docker compose down                    # arrêter (ajouter -v pour supprimer la base)
```

Pour traiter d'autres journées, modifiez `PIPELINE_DATES` dans `.env` (exemple :
`2025-01-01,2025-01-02`).

## Architecture

```mermaid
flowchart LR
    NOAA[("NOAA Marine Cadastre<br/>ais-AAAA-MM-JJ.csv.zst")]

    subgraph PIPE ["Conteneur pipeline (traitement par lots)"]
        ING["Ingestion<br/>downloader.py"] --> CLEAN["Qualité et transformation<br/>cleaning.py"]
        CLEAN --> LOAD["Chargement<br/>load.py"]
        LOAD --> KPI["Indicateurs<br/>analytics.py"]
    end

    NOAA -->|HTTPS| ING
    ING -.->|"fichier brut + journal"| FS[("./data<br/>raw, processed, reports")]
    CLEAN -.->|"Parquet + rapport JSON"| FS
    LOAD --> DB[("PostgreSQL<br/>conteneur db")]
    KPI --> DB
    API["API FastAPI<br/>conteneur api"] -->|"lecture seule"| DB
    GW["NGINX<br/>conteneur gateway, port 8080"] -->|"/api/*"| API
    CLIENT["Client<br/>navigateur, dashboard, curl"] -->|HTTP| GW
```

Seule la passerelle est exposée. La base et l'API ne sont joignables que sur le réseau interne Docker.
Les choix techniques, les alternatives et les limites sont détaillés dans
[docs/architecture.md](docs/architecture.md).

## API

| Route | Rôle |
|---|---|
| `GET /api/health` | État de l'API et de la base |
| `GET /api/statistics` | Validité, temps à quai, en mouvement et au mouillage, top 5 distance, points par navire |
| `GET /api/quality` | Rapports de qualité : rejets par motif, signalements |
| `GET /api/quality/rejects?motif=` | Lignes rejetées, pour l'audit |
| `GET /api/vessels?categorie=` | Indicateurs par navire |
| `GET /api/vessels/{mmsi}` | Indicateurs d'un navire |
| `GET /api/vessels/{mmsi}/positions` | Trajectoire d'un navire |
| `GET /api/top-vessels?n=` | Classement par distance |

Les paramètres sont validés (MMSI à 9 chiffres, catégorie dans une liste, pagination bornée). Une requête
invalide reçoit une erreur 422.

## Qualité des données

La démarche suit cinq étapes : **observer** (profilage du fichier brut), **identifier** les anomalies,
**définir** des règles justifiées par des mesures, **transformer**, puis **tracer** chaque rejet.
Les règles sont décrites dans [docs/data_quality_rules.md](docs/data_quality_rules.md), et les tables dans
[docs/data_dictionary.md](docs/data_dictionary.md).

Résultats pour le 1er janvier 2025, zone Los Angeles / Long Beach :

| Mesure | Valeur |
|---|---|
| Lignes évaluées | 133 329 |
| Lignes valides | 132 685 (**99,52 %**) |
| Rejets | 592 MMSI hors navires, 31 doublons exacts, 13 vitesses absentes, 8 doublons contradictoires |
| Signalements conservés | 67 941 statuts absents (structurels en classe B), 791 statuts incohérents |

## Indicateurs (navires commerciaux, 1er janvier 2025)

Périmètre : 110 navires commerciaux (cargos, tankers, navires à passagers, remorqueurs).

| Indicateur | Valeur |
|---|---|
| Temps total à quai | 1 304,3 h |
| Temps total en mouvement | 161,0 h |
| Temps total au mouillage | 370,1 h |
| Points par navire | min 17, médiane 450,5, max 1 236 |
| Top 5 distance (dans la zone) | PETER MAC 71,4 NM, LA ESPADA 57,1, TRIUMPHANT 46,3, DELTA AUDREY 46,2, MASTER 45,2 |

Les distances ne sont mesurées qu'à l'intérieur de la zone d'étude. Les navires qui font des allers-retours
locaux (vedettes, remorqueurs) dominent donc le classement, et les grands navires ne font que traverser.

## Tests et CI/CD

```bash
pip install -r ingestion/requirements.txt -r processing/requirements.txt pytest ruff
ruff check .
python -m pytest -v tests
```

Le workflow GitHub Actions ([.github/workflows/ci.yml](.github/workflows/ci.yml)) enchaîne trois étapes :

1. **Lint et tests unitaires** : règles de qualité et calculs testés sur des données fabriquées.
2. **Test de bout en bout** : `docker compose` complet, téléchargement réel depuis NOAA, puis requêtes de
   contrôle via la passerelle.
3. **Publication** (branche `main` seulement) : images de l'API et du pipeline publiées sur GitHub
   Container Registry, étiquetées par le commit.

## Structure du dépôt

```text
.
├── ingestion/            téléchargement et traçabilité de la source
├── processing/           qualité, chargement, indicateurs, enchaînement du pipeline
├── api/                  API REST FastAPI
├── gateway/              configuration NGINX
├── database/             schéma PostgreSQL
├── tests/                tests unitaires
├── exploration/          scripts de profilage et carte des arrêts (démarche)
├── docs/                 règles de qualité, dictionnaire de données, architecture
├── .github/workflows/    CI/CD
├── docker-compose.yml
└── .env.example
```

## Limites principales

- Prototype sur une journée et une zone ; données américaines, pas Tanger Med.
- Le temps à quai combine immobilité et statut déclaré. Un navire au mouillage dont le statut n'est pas à
  jour est compté à quai.
- Les secrets sont dans un fichier `.env` local ; en production, il faudrait un gestionnaire de secrets.
- Bonus réalisés : health checks et journaux consultables par service. Non réalisés : orchestration
  Prefect, dashboard, métriques.

La liste complète des limites et des évolutions pour la production se trouve dans
[docs/architecture.md](docs/architecture.md).