import json
import os
import sys
from datetime import datetime, UTC
from pathlib import Path

import numpy as np
import pandas as pd

DATA_DIR = Path(os.getenv("DATA_DIR", "data"))
LAT, LON = (33.60, 33.85), (-118.35, -118.05)   # P1 : zone d'étude LA / Long Beach
RULES_VERSION = "1.0"
COLUMNS = ["mmsi", "base_date_time", "longitude", "latitude", "sog", "cog", "heading",
           "vessel_name", "vessel_type", "status", "transceiver"]


def read_zone(raw_path: Path) -> pd.DataFrame:
    """Lit le fichier brut par blocs et ne garde que la zone d'étude (règle P1)."""
    parts = []
    for chunk in pd.read_csv(raw_path, compression="zstd", chunksize=1_000_000,
                             usecols=COLUMNS, dtype={"mmsi": "string"}):
        in_zone = chunk["latitude"].between(*LAT) & chunk["longitude"].between(*LON)
        parts.append(chunk[in_zone])
    return pd.concat(parts, ignore_index=True)


def apply_rules(df: pd.DataFrame, day: str, source: str):
    """Applique les règles V1-V7, F1-F2 et P2. Retourne (propres, rejets, rapport)."""
    df = df.copy()
    df["base_date_time"] = pd.to_datetime(df["base_date_time"],
                                          format="%Y-%m-%d %H:%M:%S", errors="coerce")
    motif = pd.Series(pd.NA, index=df.index, dtype="string")

    def reject(mask, code):                   # une ligne garde son premier motif de rejet
        motif[mask.fillna(True).astype(bool) & motif.isna()] = code

    reject(~df["mmsi"].str.fullmatch(r"\d{9}"), "V1_MMSI_INVALIDE")
    reject(~df["mmsi"].str[0].isin(list("234567")), "V2_MMSI_NON_NAVIRE")
    reject(df["base_date_time"].dt.normalize() != pd.Timestamp(day), "V3_DATE_INVALIDE")
    reject(~(df["latitude"].between(-90, 90) & df["longitude"].between(-180, 180)),
           "V4_POSITION_INVALIDE")
    reject(~df["sog"].between(0, 99.9), "V5_SOG_INVALIDE")

    # Doublons, recherchés parmi les lignes encore valides
    key = ["mmsi", "base_date_time"]
    cand = df[motif.isna()]
    n_values = cand.groupby(key)[["latitude", "longitude", "sog"]].transform("nunique")
    contradictory = n_values.max(axis=1) > 1
    reject(contradictory.reindex(df.index, fill_value=False), "V7_DOUBLON_CONTRADICTOIRE")
    exact = cand.duplicated(key, keep="first") & ~contradictory
    reject(exact.reindex(df.index, fill_value=False), "V6_DOUBLON_EXACT")

    # Signalements (lignes conservées) et catégorie métier
    df["status"] = df["status"].astype("Int64")
    df["flag_status_absent"] = df["status"].isna()
    df["flag_status_incoherent"] = (df["status"].isin([1, 5]) & (df["sog"] > 1)).astype(bool)
    t = df["vessel_type"]
    df["categorie"] = np.select(
        [t.between(70, 79), t.between(80, 89), t.between(60, 69),
         t.isin([31, 32, 52]), t.isin([36, 37]), t.eq(30)],
        ["cargo", "tanker", "passagers", "remorquage", "plaisance", "peche"], default="autre")
    df["source_file"] = source

    is_rejected = motif.notna()
    rejects = df.loc[is_rejected, ["mmsi", "base_date_time", "latitude", "longitude",
                                   "sog", "source_file"]].assign(motif=motif[is_rejected])
    clean = df[~is_rejected].sort_values(key).reset_index(drop=True)

    total = len(df)
    report = {
        "source_file": source,
        "regles_version": RULES_VERSION,
        "traite_le_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "lignes_evaluees": total,
        "lignes_valides": len(clean),
        "pct_valides": round(len(clean) / total * 100, 2) if total else 0.0,
        "rejets_par_motif": {k: int(v) for k, v in motif.value_counts().items()},
        "signalements": {
            "F1_STATUS_ABSENT": int(clean["flag_status_absent"].sum()),
            "F2_STATUS_INCOHERENT": int(clean["flag_status_incoherent"].sum())},
        "navires_valides": int(clean["mmsi"].nunique()),
        "navires_par_categorie": {k: int(v) for k, v in
                                  clean.groupby("categorie")["mmsi"].nunique().items()},
    }
    return clean, rejects, report


def main(day: str) -> None:
    raw = DATA_DIR / "raw" / f"ais-{day}.csv.zst"
    clean, rejects, report = apply_rules(read_zone(raw), day, raw.name)

    processed = DATA_DIR / "processed"
    reports = DATA_DIR / "reports"
    processed.mkdir(parents=True, exist_ok=True)
    reports.mkdir(parents=True, exist_ok=True)
    clean.to_parquet(processed / f"ais_clean_{day}.parquet", index=False)
    rejects.to_parquet(processed / f"ais_rejects_{day}.parquet", index=False)
    (reports / f"quality_{day}.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "2025-01-01")