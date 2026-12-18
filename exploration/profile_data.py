import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

RAW = Path("data/raw/ais-2025-01-01.csv.zst")
REPORT = Path("data/reports/profile_ais-2025-01-01.json")
LAT, LON = (33.60, 33.85), (-118.35, -118.05)   # zone d'étude LA / Long Beach (approximative)

total = 0
nulls = None
status_counts = pd.Series(dtype="int64")
mmsis = set()
zone_parts = []
anomalies = dict.fromkeys(
    ["latitude_hors_domaine", "longitude_hors_domaine", "sog_hors_domaine",
     "mmsi_non_9_chiffres", "date_illisible", "amarre_mais_sog_sup_1_noeud"], 0)

# 1. Profil global, bloc par bloc
for chunk in pd.read_csv(RAW, compression="zstd", chunksize=1_000_000,
                         dtype={"mmsi": "string"}):
    total += len(chunk)
    n = chunk.isna().sum()
    nulls = n if nulls is None else nulls + n

    lat, lon, sog = chunk["latitude"], chunk["longitude"], chunk["sog"]
    anomalies["latitude_hors_domaine"] += int((lat.notna() & ~lat.between(-90, 90)).sum())
    anomalies["longitude_hors_domaine"] += int((lon.notna() & ~lon.between(-180, 180)).sum())
    anomalies["sog_hors_domaine"] += int((sog.notna() & ~sog.between(0, 99.9)).sum())
    anomalies["mmsi_non_9_chiffres"] += int(
        (~chunk["mmsi"].str.fullmatch(r"\d{9}").fillna(False)).sum())
    dates = pd.to_datetime(chunk["base_date_time"], format="%Y-%m-%d %H:%M:%S", errors="coerce")
    anomalies["date_illisible"] += int(dates.isna().sum())
    anomalies["amarre_mais_sog_sup_1_noeud"] += int(((chunk["status"] == 5) & (sog > 1)).sum())

    status_counts = status_counts.add(chunk["status"].fillna(-1).value_counts(), fill_value=0)
    mmsis.update(chunk["mmsi"].dropna().unique())
    zone_parts.append(chunk[lat.between(*LAT) & lon.between(*LON)])

# 2. Profil détaillé de la zone portuaire (assez petite pour tenir en mémoire)
zone = pd.concat(zone_parts, ignore_index=True)
zone["base_date_time"] = pd.to_datetime(zone["base_date_time"])
zone = zone.sort_values(["mmsi", "base_date_time"])
gaps = zone.groupby("mmsi")["base_date_time"].diff().dt.total_seconds()
crosstab = pd.crosstab(zone["status"].fillna(-1), zone["sog"] < 0.5)

report = {
    "fichier": RAW.name,
    "taille_octets": RAW.stat().st_size,
    "profile_le_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    "global": {
        "lignes": total,
        "navires": len(mmsis),
        "pct_manquants": (nulls / total * 100).round(2).to_dict(),
        "anomalies": anomalies,
        "status_-1_si_vide": {str(int(k)): int(v) for k, v in status_counts.items()},
    },
    "zone_la_long_beach": {
        "lignes": len(zone),
        "navires": int(zone["mmsi"].nunique()),
        "doublons_mmsi_date": int(zone.duplicated(["mmsi", "base_date_time"]).sum()),
        "intervalles_secondes": gaps.describe(percentiles=[0.5, 0.9, 0.99]).round(1).to_dict(),
        "points_par_navire": zone["mmsi"].value_counts().describe().round(1).to_dict(),
        "status_x_immobile_sog_inf_0_5": {
            str(int(s)): {("immobile" if k else "en_mouvement"): int(v) for k, v in row.items()}
            for s, row in crosstab.iterrows()},
    },
}

REPORT.parent.mkdir(parents=True, exist_ok=True)
REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(report, ensure_ascii=False, indent=2))
print(f"\nRapport enregistré : {REPORT}")