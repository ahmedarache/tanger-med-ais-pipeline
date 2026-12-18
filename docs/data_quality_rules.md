# Règles de qualité et de calcul — données AIS

Version des règles : 1.0 (identique à `RULES_VERSION` dans `processing/cleaning.py`).

Source : NOAA Marine Cadastre, broadcast points 2025 (`ais-2025-01-01.csv.zst`).
Les règles s'appuient sur trois sources :
- le profilage du fichier brut (`data/reports/profile_ais-2025-01-01.json`) ;
- la carte des arrêts (`data/reports/carte_arrets.html`) ;
- des décisions de périmètre métier, signalées comme telles.

Ordre d'application : filtre de zone (P1), puis règles de validité (V1 à V7),
puis signalements (F1, F2) et catégorie (P2).

## 1. Règles de validité (ligne rejetée)

Dénominateur du % de validité : lignes de la zone d'étude **avant** nettoyage (133 329).
Une ligne reçoit un seul motif de rejet : le premier dans l'ordre ci-dessous.
Chaque rejet est conservé avec son motif (`data/processed/ais_rejects_<date>.parquet`).

| Code | Règle | Justification | Observé |
|---|---|---|---|
| V1 MMSI_INVALIDE | MMSI absent ou pas exactement 9 chiffres | Identifiant du navire, nécessaire à tout calcul | 0 |
| V2 MMSI_NON_NAVIRE | Premier chiffre hors 2–7 | Domaine officiel du dictionnaire NOAA 2025 ; 8 et 9 désignent d'autres émetteurs (aides à la navigation, aéronefs de recherche et sauvetage, etc.) | 592 lignes (zone) |
| V3 DATE_INVALIDE | Date illisible ou hors de la journée du fichier | Nécessaire au calcul des durées | 0 |
| V4 POSITION_INVALIDE | Latitude hors [-90, 90] ou longitude hors [-180, 180] | Nécessaire au calcul des distances | 0 |
| V5 SOG_INVALIDE | Vitesse absente ou hors [0, 99,9] nœuds | Nécessaire à la distinction arrêt / mouvement | 0,22 % absentes (global) |
| V6 DOUBLON_EXACT | Même MMSI et même date, valeurs identiques : on garde la première | Copie redondante | 31 lignes (zone) |
| V7 DOUBLON_CONTRADICTOIRE | Même MMSI et même date, positions ou vitesses différentes : toutes rejetées | Impossible de savoir laquelle est vraie | 4 groupes, soit 8 lignes (zone) |

Les contrôles sans anomalie observée (V1, V3) sont conservés : ils protègent le pipeline
si un autre jour ou une autre source est traité.

V4 ne peut pas se déclencher avec la zone actuelle : le filtre P1, appliqué avant,
exclut déjà les positions hors domaine. Il reste un garde-fou si la zone est élargie
ou supprimée.

## 2. Signalements (ligne conservée, marquée)

| Code | Règle | Justification |
|---|---|---|
| F1 STATUS_ABSENT | Statut de navigation vide | Structurel en classe B : 100 % vides, car ces émetteurs n'envoient pas ce champ. 7,3 % de vides en classe A (global). 51 % de vides dans la zone, dominée par la plaisance (classe B). |
| F2 STATUS_INCOHERENT | Déclaré amarré (5) ou au mouillage (1) avec une vitesse > 1 nœud | Statut déclaratif, souvent non mis à jour : 52 406 points « amarré » à plus de 1 nœud (global ; le statut 1 n'a pas été mesuré). Seuil volontairement plus large que C1 (0,5 nœud) pour ne pas signaler le simple bruit GPS d'un navire à quai. |

Le statut 0 (« en route au moteur ») est accepté, même s'il sort du domaine 1–14 du dictionnaire.
C'est un code AIS valide. L'écart est documenté, pas corrigé.

## 3. Règles de périmètre (filtre métier, pas d'invalidité)

Une ligne hors périmètre n'est pas invalide : elle n'entre pas dans le % de validité.

| Code | Règle | Justification |
|---|---|---|
| P1 ZONE | Latitude 33,60–33,85, longitude -118,35 à -118,05 (LA / Long Beach, rectangle approximatif) | Grand port à conteneurs, proche de Tanger Med par sa nature. Le rectangle inclut aussi des zones de mouillage, d'où la règle C5. |
| P2 CATEGORIE | Catégorie dérivée de `vessel_type` : cargo 70–79, tanker 80–89, passagers 60–69, remorquage 31, 32 et 52, pêche 30, plaisance 36–37, autre (y compris type absent) | Décision métier : 53 % des navires de la zone sont de la plaisance, hors sujet pour un port de commerce |

**Navires commerciaux** = cargo, tanker, passagers et remorquage.
Toutes les catégories sont stockées ; les indicateurs de temps et de distance portent sur
les navires commerciaux. Le nombre de points par navire et le % de validité portent sur toute la zone.

## 4. Règles de calcul des indicateurs

Les points d'un navire, triés par date, forment des segments (point n → point n+1).

| Code | Règle | Justification |
|---|---|---|
| C1 SEUIL_MOUVEMENT | En mouvement si SOG ≥ 0,5 nœud | Au-dessous, la variation vient surtout du bruit GPS d'un navire arrêté. Hypothèse, sensibilité à tester avec 0,3 et 1,0. |
| C2 INTERVALLE_MAX | Segment de plus de 15 min exclu des durées et des distances | 99 % des intervalles ≤ 719 s ; au-delà, le navire n'est pas observé (maximum observé : 22,3 h) |
| C3 SAUT_POSITION | Segment exclu de la distance si sa vitesse implicite dépasse 50 nœuds | Protège le top 5 contre les sauts GPS. Hypothèse : les navires de commerce les plus rapides (ferries rapides) restent sous ce seuil. Nombre de segments exclus à mesurer. |
| C4 ETAT_SEGMENT | Un segment prend l'état de son point de départ | Convention simple, documentée |
| C5 A_QUAI | Segment d'un navire commercial, immobile (SOG < 0,5 nœud) et non déclaré au mouillage (status ≠ 1). Un statut vide est compté à quai. | La carte des arrêts montre que les mouillages (status 1) forment des cercles d'évitage en eau libre, et que les amarrages (status 5) se trouvent sur les quais. Les navires commerciaux sont surtout de classe A, donc le statut est en général renseigné. |

### Limites de C5 et évolution

- Un navire à l'ancre dont le statut n'est pas mis à jour est compté à quai
  (cas visible sur la carte : un point « amarré » au milieu d'un cercle d'évitage).
- Un navire commercial immobile sans statut est compté à quai.
- Évolution pour la production : géorepérage des terminaux à partir des limites officielles du port.