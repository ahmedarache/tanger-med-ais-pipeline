import json
import os
import sys

import numpy as np
import pandas as pd
from sqlalchemy import create_engine, text

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+psycopg2://ais:ais@localhost:5432/ais")
SEUIL_MOUVEMENT_KN = 0.5      # C1
INTERVALLE_MAX_S = 900        # C2 (15 min)
VITESSE_MAX_KN = 50           # C3
COMMERCIAUX = ["cargo", "tanker", "passagers", "remorquage"]   # P2
RAYON_TERRE_NM = 3440.065


def haversine_nm(lat1, lon1, lat2, lon2):
    """Distance sur la sphère terrestre, en milles nautiques."""
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 2 * RAYON_TERRE_NM * np.arcsin(np.sqrt(a))


def vessel_stats(points: pd.DataFrame) -> pd.DataFrame:
    """Indicateurs par navire. Un segment relie un point au suivant et prend l'état du départ (C4)."""
    p = points.sort_values(["mmsi", "base_date_time"]).copy()
    g = p.groupby("mmsi")
    p["dt_s"] = (g["base_date_time"].shift(-1) - p["base_date_time"]).dt.total_seconds()
    p["dist_nm"] = haversine_nm(p["latitude"], p["longitude"],
                                g["latitude"].shift(-1), g["longitude"].shift(-1))

    observe = p["dt_s"].between(0, INTERVALLE_MAX_S, inclusive="right").to_numpy()      # C2
    vitesse_kn = (p["dist_nm"] / (p["dt_s"] / 3600)).to_numpy()
    mouvement = (p["sog"] >= SEUIL_MOUVEMENT_KN).to_numpy()                             # C1
    mouillage = ~mouvement & p["status"].fillna(-1).eq(1).to_numpy()
    quai = ~mouvement & ~mouillage                                                      # C5
    dt = p["dt_s"].fillna(0).to_numpy()

    p["dist_retenue"] = np.where(observe & (vitesse_kn <= VITESSE_MAX_KN), p["dist_nm"], 0.0)  # C3
    p["t_mouvement"] = np.where(observe & mouvement, dt, 0.0)
    p["t_quai"] = np.where(observe & quai, dt, 0.0)
    p["t_mouillage"] = np.where(observe & mouillage, dt, 0.0)
    p["t_non_observe"] = np.where(~observe, dt, 0.0)

    stats = p.groupby("mmsi").agg(
        vessel_name=("vessel_name", "first"), categorie=("categorie", "first"),
        nb_points=("mmsi", "size"), distance_nm=("dist_retenue", "sum"),
        temps_mouvement_h=("t_mouvement", "sum"), temps_a_quai_h=("t_quai", "sum"),
        temps_mouillage_h=("t_mouillage", "sum"), temps_non_observe_h=("t_non_observe", "sum"),
    ).reset_index()
    hours = ["temps_mouvement_h", "temps_a_quai_h", "temps_mouillage_h", "temps_non_observe_h"]
    stats[hours] = stats[hours] / 3600
    return stats.round(3)


def summary(stats: pd.DataFrame, pct_valides: float) -> dict:
    """Résumé demandé par l'exercice, calculé sur les navires commerciaux (P2)."""
    com = stats[stats["categorie"].isin(COMMERCIAUX)]
    return {
        "pct_donnees_valides": pct_valides,
        "navires_commerciaux": len(com),
        "temps_total_a_quai_h": round(com["temps_a_quai_h"].sum(), 1),
        "temps_total_en_mouvement_h": round(com["temps_mouvement_h"].sum(), 1),
        "temps_total_au_mouillage_h": round(com["temps_mouillage_h"].sum(), 1),
        "top5_distance": com.nlargest(5, "distance_nm")[
            ["mmsi", "vessel_name", "categorie", "distance_nm"]].to_dict("records"),
        "points_par_navire": {"min": int(com["nb_points"].min()),
                              "mediane": float(com["nb_points"].median()),
                              "max": int(com["nb_points"].max())},
    }


def main(day: str) -> None:
    source = f"ais-{day}.csv.zst"
    engine = create_engine(DATABASE_URL)
    with engine.connect() as conn:
        points = pd.read_sql(text("""
            SELECT mmsi, base_date_time, latitude, longitude, sog, status, vessel_name, categorie
            FROM vessel_positions WHERE source_file = :s"""), conn, params={"s": source})
        pct = conn.execute(text("SELECT pct_valides FROM quality_reports WHERE source_file = :s"),
                           {"s": source}).scalar_one()

    stats = vessel_stats(points).assign(source_file=source)
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM vessel_stats WHERE source_file = :s"), {"s": source})
        stats.to_sql("vessel_stats", conn, if_exists="append", index=False)

    print(json.dumps(summary(stats, float(pct)), ensure_ascii=False, indent=2, default=float))
    print("\nPoints par navire (10 premiers) :")
    print(stats.nlargest(10, "nb_points")[["mmsi", "vessel_name", "categorie", "nb_points"]]
          .to_string(index=False))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "2025-01-01")