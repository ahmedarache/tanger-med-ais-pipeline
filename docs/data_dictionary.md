# Dictionnaire de données

Source : NOAA Marine Cadastre, *Nationwide Automatic Identification System*, points 2025
([dictionnaire officiel](https://coast.noaa.gov/data/marinecadastre/ais/data-dictionary.pdf)).
Les heures sont en UTC, les vitesses en nœuds et les distances en milles nautiques (1 NM = 1,852 km).

## vessel_positions : points AIS valides

| Colonne | Type | Description | Origine |
|---|---|---|---|
| `mmsi` | VARCHAR(9) | Identifiant du navire, 9 chiffres commençant par 2 à 7 | Source |
| `base_date_time` | TIMESTAMP | Date et heure de la position (UTC) | Source |
| `latitude`, `longitude` | DOUBLE | Position en degrés décimaux (WGS84) | Source |
| `sog` | REAL | Vitesse sur le fond (nœuds) | Source |
| `cog` | REAL | Route sur le fond (degrés) | Source |
| `heading` | REAL | Cap vrai (degrés), souvent absent | Source |
| `vessel_name` | TEXT | Nom du navire | Source |
| `vessel_type` | INTEGER | Code de type AIS | Source |
| `categorie` | TEXT | cargo, tanker, passagers, remorquage, plaisance, peche, autre | Calculée (règle P2) |
| `status` | INTEGER | Statut de navigation déclaré (0 en route, 1 au mouillage, 5 amarré…) | Source |
| `transceiver` | CHAR(1) | Classe d'émetteur A ou B | Source |
| `flag_status_absent` | BOOLEAN | Statut vide (structurel en classe B) | Calculée (F1) |
| `flag_status_incoherent` | BOOLEAN | Déclaré amarré ou au mouillage avec une vitesse > 1 nœud | Calculée (F2) |
| `source_file` | TEXT | Fichier source, pour le lignage | Pipeline |

Clé primaire : `(mmsi, base_date_time)`.

## rejected_records : lignes rejetées

| Colonne | Description |
|---|---|
| `mmsi`, `base_date_time`, `latitude`, `longitude`, `sog` | Valeurs d'origine |
| `motif` | Code de la première règle non respectée (V1 à V7) |
| `source_file` | Fichier source |

## quality_reports : un rapport par fichier

| Colonne | Description |
|---|---|
| `source_file` | Fichier source (clé primaire) |
| `regles_version` | Version des règles appliquées |
| `traite_le` | Date du traitement (UTC) |
| `lignes_evaluees`, `lignes_valides`, `pct_valides` | Mesure de la validité |
| `details` | Rapport complet en JSON : rejets par motif, signalements, navires par catégorie |

## vessel_stats : indicateurs par navire et par fichier

| Colonne | Description |
|---|---|
| `mmsi`, `source_file` | Clé primaire |
| `vessel_name`, `categorie` | Identification |
| `nb_points` | Nombre de positions valides |
| `distance_nm` | Distance parcourue dans la zone (milles nautiques) |
| `temps_mouvement_h` | Heures avec une vitesse d'au moins 0,5 nœud |
| `temps_a_quai_h` | Heures immobile, hors statut « au mouillage » |
| `temps_mouillage_h` | Heures immobile avec le statut « au mouillage » |
| `temps_non_observe_h` | Heures dans des trous de plus de 15 min |