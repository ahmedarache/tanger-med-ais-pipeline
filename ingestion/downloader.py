import csv
import hashlib
import os
import sys
from datetime import datetime, UTC
from pathlib import Path

import requests

URL_TEMPLATE = "https://noaaocm.blob.core.windows.net/ais/csv2/csv{year}/ais-{day}.csv.zst"
DATA_DIR = Path(os.getenv("DATA_DIR", "data"))
ZSTD_MAGIC = bytes.fromhex("28b52ffd")       # signature d'un fichier Zstandard


def check_format(path: Path) -> None:
    """Vérifie le contenu réel du fichier, pas seulement son extension."""
    with path.open("rb") as f:
        if f.read(4) != ZSTD_MAGIC:
            raise ValueError(f"{path.name} n'est pas un fichier Zstandard (signature invalide)")


def log_ingestion(url: str, path: Path, sha256: str) -> None:
    log_file = DATA_DIR / "ingestion_log.csv"
    is_new = not log_file.exists()
    with log_file.open("a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        if is_new:
            writer.writerow(["ingested_at_utc", "source_url", "file", "size_bytes", "sha256"])
        writer.writerow([datetime.now(UTC).isoformat(), url, path.name,
                         path.stat().st_size, sha256])


def download(day: str) -> Path:
    target = DATA_DIR / "raw" / f"ais-{day}.csv.zst"
    if target.exists():                      # idempotence : on ne retélécharge pas
        check_format(target)
        print(f"[ingestion] Déjà présent, non retéléchargé : {target}")
        return target

    url = URL_TEMPLATE.format(year=day[:4], day=day)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(target.name + ".part")
    digest = hashlib.sha256()
    print(f"[ingestion] Téléchargement : {url}")
    with requests.get(url, stream=True, timeout=60) as response:
        response.raise_for_status()
        with tmp.open("wb") as f:
            for block in response.iter_content(1024 * 1024):
                f.write(block)
                digest.update(block)

    check_format(tmp)
    tmp.replace(target)
    log_ingestion(url, target, digest.hexdigest())
    print(f"[ingestion] Téléchargé : {target} ({target.stat().st_size} octets)")
    return target


if __name__ == "__main__":
    download(sys.argv[1] if len(sys.argv) > 1 else "2025-01-01")