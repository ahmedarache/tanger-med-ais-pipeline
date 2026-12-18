import os

from prefect import flow, task

from ingestion.downloader import download
from processing import analytics, cleaning, load


@task(name="ingestion", retries=3, retry_delay_seconds=30)      # réseau : peut échouer temporairement
def ingestion_task(day: str) -> str:
    return str(download(day))


@task(name="qualite")                                          # déterministe : pas de nouvelle tentative
def qualite_task(day: str) -> None:
    cleaning.main(day)


@task(name="chargement", retries=2, retry_delay_seconds=10)    # base : peut être momentanément indisponible
def chargement_task(day: str) -> None:
    load.main(day)


@task(name="indicateurs")
def indicateurs_task(day: str) -> None:
    analytics.main(day)


@flow(name="pipeline-ais", log_prints=True)
def pipeline_ais(dates: list[str]) -> None:
    for day in dates:
        ingestion_task(day)
        qualite_task(day)
        chargement_task(day)
        indicateurs_task(day)


if __name__ == "__main__":
    dates = [d.strip() for d in os.getenv("PIPELINE_DATES", "2025-01-01").split(",")]
    pipeline_ais(dates)