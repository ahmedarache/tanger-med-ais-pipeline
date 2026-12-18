import json
import os
import sys
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, text

DATA_DIR = Path(os.getenv("DATA_DIR", "data"))
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+psycopg2://ais:ais@localhost:5432/ais")


def main(day: str) -> None:
    clean = pd.read_parquet(DATA_DIR / "processed" / f"ais_clean_{day}.parquet")
    rejects = pd.read_parquet(DATA_DIR / "processed" / f"ais_rejects_{day}.parquet")
    report = json.loads((DATA_DIR / "reports" / f"quality_{day}.json").read_text(encoding="utf-8"))
    source = report["source_file"]
    clean["vessel_type"] = clean["vessel_type"].astype("Int64")

    engine = create_engine(DATABASE_URL)
    with engine.begin() as conn:            # une transaction : tout est chargé, ou rien
        for table in ("vessel_positions", "rejected_records", "quality_reports"):
            conn.execute(text(f"DELETE FROM {table} WHERE source_file = :s"), {"s": source})
        clean.to_sql("vessel_positions", conn, if_exists="append", index=False,
                     method="multi", chunksize=5000)
        rejects.to_sql("rejected_records", conn, if_exists="append", index=False,
                       method="multi", chunksize=5000)
        conn.execute(text("""
            INSERT INTO quality_reports (source_file, regles_version, traite_le, lignes_evaluees,
                                         lignes_valides, pct_valides, details)
            VALUES (:source_file, :regles_version, :traite_le, :lignes_evaluees,
                    :lignes_valides, :pct_valides, CAST(:details AS JSONB))"""),
            {**{k: report[k] for k in ("source_file", "regles_version", "lignes_evaluees",
                                       "lignes_valides", "pct_valides")},
             "traite_le": report["traite_le_utc"],
             "details": json.dumps(report, ensure_ascii=False)})

    print(f"Chargé : {len(clean)} points, {len(rejects)} rejets, rapport {source}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "2025-01-01")