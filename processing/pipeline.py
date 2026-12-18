import os

from ingestion.downloader import download
from processing import analytics, cleaning, load


def run(day: str) -> None:
    print(f"[pipeline] ===== {day} =====")
    download(day)          # 1. Ingestion
    cleaning.main(day)     # 2. Transformation + rapport de qualité
    load.main(day)         # 3. Stockage PostgreSQL
    analytics.main(day)    # 4. Indicateurs


if __name__ == "__main__":
    for day in os.getenv("PIPELINE_DATES", "2025-01-01").split(","):
        run(day.strip())
    print("[pipeline] Terminé")