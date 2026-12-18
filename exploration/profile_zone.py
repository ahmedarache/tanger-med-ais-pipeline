from pathlib import Path

import pandas as pd

RAW = Path("data/raw/ais-2025-01-01.csv.zst")
ZONE_FILE = Path("data/interim/zone_la_lb_2025-01-01.parquet")
LAT, LON = (33.60, 33.85), (-118.35, -118.05)

# Une seule lecture du fichier brut : contrôle global + extraction de la zone
status_vide_par_classe = pd.DataFrame()
parts = []
for chunk in pd.read_csv(RAW, compression="zstd", chunksize=1_000_000,
                         dtype={"mmsi": "string"}):
    ct = pd.crosstab(chunk["transceiver"].fillna("vide"),
                     chunk["status"].isna().map({True: "status_vide", False: "status_present"}))
    status_vide_par_classe = status_vide_par_classe.add(ct, fill_value=0)
    parts.append(chunk[chunk["latitude"].between(*LAT) & chunk["longitude"].between(*LON)])

zone = pd.concat(parts, ignore_index=True)
zone["base_date_time"] = pd.to_datetime(zone["base_date_time"])
ZONE_FILE.parent.mkdir(parents=True, exist_ok=True)
zone.to_parquet(ZONE_FILE, index=False)

print("1. Status vide par classe d'émetteur (global) :")
print(status_vide_par_classe.astype(int))

navires = zone.groupby("mmsi").agg(type=("vessel_type", "first"),
                                   classe=("transceiver", "first"),
                                   points=("mmsi", "size"))
print("\n2. Navires de la zone par classe :\n", navires["classe"].value_counts().to_string())
print("\n   Navires par vessel_type (15 plus fréquents) :\n",
      navires["type"].value_counts(dropna=False).head(15).to_string())
print("\n   Premier chiffre du MMSI :\n", zone["mmsi"].str[0].value_counts().to_string())

dup = zone[zone.duplicated(["mmsi", "base_date_time"], keep=False)]
contradictoires = (dup.groupby(["mmsi", "base_date_time"])[["latitude", "longitude", "sog"]]
                   .nunique().max(axis=1).gt(1).sum())
print(f"\n3. Doublons : {len(dup)} lignes concernées, "
      f"{contradictoires} groupes avec des positions ou vitesses différentes")

print("\n4. Navires avec le plus de points :")
for mmsi in navires["points"].nlargest(3).index:
    v = zone[zone["mmsi"] == mmsi]
    print(f"   {mmsi} | {v['points'].size if 'points' in v else len(v)} points | "
          f"noms : {v['vessel_name'].dropna().unique().tolist()} | "
          f"classes : {v['transceiver'].dropna().unique().tolist()} | "
          f"intervalle médian : {v['base_date_time'].diff().dt.total_seconds().median()} s")

print(f"\nZone enregistrée : {ZONE_FILE}")