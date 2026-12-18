FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 DATA_DIR=/data

# Dépendances d'abord : Docker réutilise cette couche tant que les requirements ne changent pas
COPY ingestion/requirements.txt ingestion/requirements.txt
COPY processing/requirements.txt processing/requirements.txt
RUN pip install --no-cache-dir -r ingestion/requirements.txt -r processing/requirements.txt

COPY ingestion/ ingestion/
COPY processing/ processing/
CMD ["python", "-m", "processing.pipeline"]