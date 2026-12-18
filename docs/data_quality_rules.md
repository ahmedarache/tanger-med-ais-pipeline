# Règles de qualité et de calcul : données AIS

Source : NOAA Marine Cadastre, points AIS 2025 (`ais-2025-01-01.csv.zst`).
Chaque règle est justifiée par une mesure du profilage (`exploration/profile_data.py`,
`exploration/profile_zone.py`). Version des règles : **1.0**.

## Démarche

1. **Observer** : profiler le fichier brut sans le modifier.
2. **Identifier** : relever les anomalies et les incohérences.
3. **Définir** : écrire des règles justifiées par des mesures.
4. **Transformer** : appliquer les règles (`processing/cleaning.py`).
5. **Tracer** : conserver les statistiques et le motif de chaque rejet.

## Constats du profilage (1er janvier 2025)

- 7 337 208 lignes, 16 286 navires. Aucune coordonnée, vitesse, date ou MMSI hors domaine : NOAA a déjà
  fait le nettoyage technique. Les problèmes restants sont sémantiques.
- `status` absent dans 35 % des lignes, et dans 100 % des lignes de classe B (le champ n'existe pas dans
  leurs messages).
- 52 406 lignes déclarées « amarré » avec une vitesse supérieure à 1 nœud.
- Zone d'étude : 133 329 lignes, 326 navires, dont 53 % de plaisance. Intervalle médian de 179 s ;
  99 % des intervalles font moins de 719 s ; maximum de 22,3 h.

## 1. Règles de validité (ligne rejetée)

Dénominateur du pourcentage de validité : lignes de la zone d'étude **avant** nettoyage (133 329).
Une ligne reçoit un seul motif : le premier dans l'ordre ci-dessous.

| Code | Règle | Justification | Observé (zone) |
|---|---|---|---|
| V1 MMSI_INVALIDE | MMSI absent ou différent de 9 chiffres | Identifiant nécessaire à tout calcul | 0 |
| V2 MMSI_NON_NAVIRE | Premier chiffre hors de 2 à 7 | Domaine du dictionnaire NOAA 2025 (aides à la navigation, aéronefs de sauvetage…) | 592 |
| V3 DATE_INVALIDE | Date illisible ou hors de la journée du fichier | Nécessaire aux durées | 0 |
| V4 POSITION_INVALIDE | Latitude hors de [-90, 90] ou longitude hors de [-180, 180] | Nécessaire aux distances | 0 |
| V5 SOG_INVALIDE | Vitesse absente ou hors de [0 ; 99,9] nœuds | Nécessaire à la distinction arrêt / mouvement | 13 |
| V6 DOUBLON_EXACT | Même MMSI et même date, valeurs identiques : la première ligne est gardée | Copie redondante | 31 |
| V7 DOUBLON_CONTRADICTOIRE | Même MMSI et même date, position ou vitesse différente : toutes rejetées | Impossible de savoir laquelle est vraie | 8 |

Les contrôles sans anomalie observée (V1, V3, V4) sont conservés : ils protègent le pipeline pour une autre
journée ou une autre source. Le filtre de zone (P1) exclut aussi les positions absentes ou hors domaine.

**Résultat : 132 685 lignes valides sur 133 329, soit 99,52 %.**

## 2. Signalements (ligne conservée, marquée)

| Code | Règle | Justification | Observé |
|---|---|---|---|
| F1 STATUS_ABSENT | Statut de navigation vide | Structurel en classe B, 7,3 % en classe A | 67 941 |
| F2 STATUS_INCOHERENT | Déclaré amarré (5) ou au mouillage (1) avec une vitesse > 1 nœud | Statut déclaratif, souvent non mis à jour | 791 |

Le statut 0 (« en route au moteur ») est accepté bien qu'il soit hors du domaine 1 à 14 indiqué par le
dictionnaire : c'est un code AIS valide. L'écart est documenté, pas corrigé.

## 3. Règles de périmètre (filtre métier, pas d'invalidité)

| Code | Règle | Justification |
|---|---|---|
| P1 ZONE | Latitude 33,60 à 33,85, longitude -118,35 à -118,05 | Port à conteneurs de Los Angeles / Long Beach |
| P2 CATEGORIE | Cargo 70-79, tanker 80-89, passagers 60-69, remorquage 31, 32 et 52, plaisance 36-37, pêche 30, autre | Indicateurs calculés sur les navires commerciaux (cargo, tanker, passagers, remorquage) |

## 4. Règles de calcul des indicateurs

| Code | Règle | Justification |
|---|---|---|
| C1 SEUIL_MOUVEMENT | En mouvement si SOG ≥ 0,5 nœud | En dessous, la variation vient surtout du bruit GPS d'un navire arrêté |
| C2 INTERVALLE_MAX | Segment de plus de 15 min exclu des durées et des distances (« non observé ») | 99 % des intervalles font moins de 719 s |
| C3 SAUT_POSITION | Segment exclu de la distance si la vitesse implicite dépasse 50 nœuds | Protège le classement contre les sauts GPS |
| C4 ETAT_SEGMENT | Un segment prend l'état de son point de départ | Convention simple et documentée |
| C5 A_QUAI | Immobile (SOG < 0,5 nœud) et statut différent de 1 (au mouillage) | La carte des arrêts montre que les mouillages (statut 1) tracent des cercles d'évitage en eau libre, et que les amarrages (statut 5) se trouvent sur les quais |

**Limite de C5** : un navire au mouillage dont le statut n'est pas à jour est compté à quai.
**Évolution** : géorepérage des terminaux à partir des limites officielles du port.

## 5. Tests

Les règles V1 à V7, F1, F2, P2, C1, C2, C3 et C5 sont vérifiées par `tests/test_quality.py` et
`tests/test_analytics.py`, exécutés à chaque envoi de code par le CI.