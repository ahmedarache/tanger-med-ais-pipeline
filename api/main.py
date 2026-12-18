import os
from typing import Literal

from fastapi import FastAPI, HTTPException, Path, Query
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+psycopg2://ais:ais@localhost:5432/ais")
COMMERCIAUX = ["cargo", "tanker", "passagers", "remorquage"]
Categorie = Literal["cargo", "tanker", "passagers", "remorquage", "plaisance", "peche", "autre"]
MMSI = Path(pattern=r"^\d{9}$", description="Identifiant MMSI à 9 chiffres")

engine = create_engine(DATABASE_URL, pool_pre_ping=True)
app = FastAPI(title="API trafic maritime AIS", version="1.0",
              description="Prototype : données NOAA Marine Cadastre, zone Los Angeles / Long Beach",
              docs_url="/api/docs", openapi_url="/api/openapi.json")


def fetch_all(sql: str, **params) -> list[dict]:
    """Exécute une requête en lecture avec des paramètres liés (protection contre l'injection SQL)."""
    with engine.connect() as conn:
        return [dict(row) for row in conn.execute(text(sql), params).mappings()]


def resolve_source(source_file: str | None) -> str:
    """Fichier demandé, sinon le dernier fichier traité."""
    if source_file:
        return source_file
    rows = fetch_all("SELECT source_file FROM quality_reports ORDER BY traite_le DESC LIMIT 1")
    if not rows:
        raise HTTPException(404, "Aucune donnée chargée")
    return rows[0]["source_file"]


@app.get("/api/health")
def health():
    try:
        fetch_all("SELECT 1")
    except SQLAlchemyError:
        raise HTTPException(503, detail={"status": "degraded", "database": "unreachable"})
    return {"status": "ok", "database": "ok"}


@app.get("/api/statistics")
def statistics(source_file: str | None = None):
    source = resolve_source(source_file)
    quality = fetch_all("""SELECT lignes_evaluees, lignes_valides, pct_valides
                           FROM quality_reports WHERE source_file = :s""", s=source)
    if not quality:
        raise HTTPException(404, f"Fichier inconnu : {source}")
    totals = fetch_all("""
        SELECT COUNT(*) AS navires_commerciaux,
               ROUND(SUM(temps_a_quai_h)::numeric, 1)    AS temps_total_a_quai_h,
               ROUND(SUM(temps_mouvement_h)::numeric, 1) AS temps_total_en_mouvement_h,
               ROUND(SUM(temps_mouillage_h)::numeric, 1) AS temps_total_au_mouillage_h,
               MIN(nb_points) AS points_min,
               percentile_cont(0.5) WITHIN GROUP (ORDER BY nb_points) AS points_mediane,
               MAX(nb_points) AS points_max
        FROM vessel_stats WHERE source_file = :s AND categorie = ANY(:cats)""",
        s=source, cats=COMMERCIAUX)[0]
    return {"source_file": source,
            "perimetre": "navires commerciaux : " + ", ".join(COMMERCIAUX),
            "qualite": quality[0], **totals,
            "top5_distance": top_vessels(n=5, categorie=None, source_file=source)}


@app.get("/api/quality")
def quality():
    return fetch_all("""
        SELECT source_file, regles_version, traite_le, lignes_evaluees, lignes_valides, pct_valides,
               details -> 'rejets_par_motif' AS rejets_par_motif,
               details -> 'signalements'     AS signalements
        FROM quality_reports ORDER BY traite_le DESC""")


@app.get("/api/quality/rejects")
def rejects(motif: str | None = None,
            limit: int = Query(100, ge=1, le=1000), offset: int = Query(0, ge=0)):
    return fetch_all("""
        SELECT mmsi, base_date_time, latitude, longitude, sog, motif, source_file
        FROM rejected_records
        WHERE CAST(:motif AS TEXT) IS NULL OR motif = :motif
        ORDER BY id LIMIT :limit OFFSET :offset""", motif=motif, limit=limit, offset=offset)


@app.get("/api/vessels")
def vessels(categorie: Categorie | None = None, source_file: str | None = None,
            limit: int = Query(100, ge=1, le=1000), offset: int = Query(0, ge=0)):
    return fetch_all("""
        SELECT * FROM vessel_stats
        WHERE source_file = :s AND (CAST(:c AS TEXT) IS NULL OR categorie = :c)
        ORDER BY mmsi LIMIT :limit OFFSET :offset""",
        s=resolve_source(source_file), c=categorie, limit=limit, offset=offset)


@app.get("/api/vessels/{mmsi}")
def vessel(mmsi: str = MMSI, source_file: str | None = None):
    rows = fetch_all("SELECT * FROM vessel_stats WHERE mmsi = :m AND source_file = :s",
                     m=mmsi, s=resolve_source(source_file))
    if not rows:
        raise HTTPException(404, f"Navire {mmsi} introuvable")
    return rows[0]


@app.get("/api/vessels/{mmsi}/positions")
def positions(mmsi: str = MMSI, limit: int = Query(500, ge=1, le=5000),
              offset: int = Query(0, ge=0)):
    return fetch_all("""
        SELECT base_date_time, latitude, longitude, sog, cog, status,
               flag_status_absent, flag_status_incoherent
        FROM vessel_positions WHERE mmsi = :m
        ORDER BY base_date_time LIMIT :limit OFFSET :offset""", m=mmsi, limit=limit, offset=offset)


@app.get("/api/top-vessels")
def top_vessels(n: int = Query(5, ge=1, le=50), categorie: Categorie | None = None,
                source_file: str | None = None):
    cats = [categorie] if categorie else COMMERCIAUX
    return fetch_all("""
        SELECT mmsi, vessel_name, categorie, ROUND(distance_nm::numeric, 1) AS distance_nm
        FROM vessel_stats WHERE source_file = :s AND categorie = ANY(:cats)
        ORDER BY distance_nm DESC LIMIT :n""", s=resolve_source(source_file), cats=cats, n=n)