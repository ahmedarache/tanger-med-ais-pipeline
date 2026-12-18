-- Points AIS valides (après règles V1-V7)
CREATE TABLE IF NOT EXISTS vessel_positions (
    mmsi                   VARCHAR(9)       NOT NULL,
    base_date_time         TIMESTAMP        NOT NULL,   -- UTC
    latitude               DOUBLE PRECISION NOT NULL,
    longitude              DOUBLE PRECISION NOT NULL,
    sog                    REAL             NOT NULL,   -- noeuds
    cog                    REAL,
    heading                REAL,
    vessel_name            TEXT,
    vessel_type            INTEGER,
    categorie              TEXT             NOT NULL,   -- règle P2
    status                 INTEGER,
    transceiver            CHAR(1),
    flag_status_absent     BOOLEAN          NOT NULL,   -- F1
    flag_status_incoherent BOOLEAN          NOT NULL,   -- F2
    source_file            TEXT             NOT NULL,
    PRIMARY KEY (mmsi, base_date_time)                  -- garantit l'absence de doublons
);

-- Lignes rejetées, avec leur motif (traçabilité)
CREATE TABLE IF NOT EXISTS rejected_records (
    id             BIGSERIAL PRIMARY KEY,
    mmsi           TEXT,
    base_date_time TIMESTAMP,
    latitude       DOUBLE PRECISION,
    longitude      DOUBLE PRECISION,
    sog            REAL,
    motif          TEXT NOT NULL,
    source_file    TEXT NOT NULL
);

-- Un rapport de qualité par fichier traité
CREATE TABLE IF NOT EXISTS quality_reports (
    source_file     TEXT PRIMARY KEY,
    regles_version  TEXT         NOT NULL,
    traite_le       TIMESTAMPTZ  NOT NULL,
    lignes_evaluees INTEGER      NOT NULL,
    lignes_valides  INTEGER      NOT NULL,
    pct_valides     NUMERIC(5,2) NOT NULL,
    details         JSONB        NOT NULL
);

-- Indicateurs par navire (règles C1-C5)
CREATE TABLE IF NOT EXISTS vessel_stats (
    mmsi                VARCHAR(9)       NOT NULL,
    source_file         TEXT             NOT NULL,
    vessel_name         TEXT,
    categorie           TEXT             NOT NULL,
    nb_points           INTEGER          NOT NULL,
    distance_nm         DOUBLE PRECISION NOT NULL,
    temps_mouvement_h   DOUBLE PRECISION NOT NULL,
    temps_a_quai_h      DOUBLE PRECISION NOT NULL,
    temps_mouillage_h   DOUBLE PRECISION NOT NULL,
    temps_non_observe_h DOUBLE PRECISION NOT NULL,
    PRIMARY KEY (mmsi, source_file)
);