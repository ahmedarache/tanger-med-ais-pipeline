import pandas as pd
import pytest

from processing.cleaning import apply_rules

DAY = "2025-01-01"


def row(mmsi="367000001", t="2025-01-01 00:00:00", lat=33.7, sog=0.0, status=5.0, vtype=70.0):
    """Une ligne AIS correcte par défaut ; on ne change que ce qu'on veut tester."""
    return {"mmsi": mmsi, "base_date_time": t, "longitude": -118.2, "latitude": lat,
            "sog": sog, "cog": 0.0, "heading": None, "vessel_name": "TEST",
            "vessel_type": vtype, "status": status, "transceiver": "A"}


def run(rows):
    df = pd.DataFrame(rows).astype({"mmsi": "string"})
    return apply_rules(df, DAY, "test.csv.zst")


def test_mmsi_invalide_est_rejete():
    propres, __dict__, rapport = run([row(), row(mmsi="12345")])
    assert len(propres) == 1
    assert rapport["rejets_par_motif"] == {"V1_MMSI_INVALIDE": 1}


def test_chaque_regle_de_validite():
    propres, _, rapport = run([
        row(),                                                   # valide
        row(mmsi="12345"),                                       # V1 : pas 9 chiffres
        row(mmsi="970000001"),                                   # V2 : pas un navire
        row(t="2025-01-02 00:00:00"),                            # V3 : hors de la journée
        row(t="2025-01-01 00:04:00", lat=None),                  # V4 : position absente
        row(t="2025-01-01 00:01:00", sog=None),                  # V5 : vitesse absente
        row(t="2025-01-01 00:02:00"),                            # V6 : copie identique...
        row(t="2025-01-01 00:02:00"),                            #      ...une seule est gardée
        row(t="2025-01-01 00:03:00", lat=33.70),                 # V7 : même instant,
        row(t="2025-01-01 00:03:00", lat=33.71),                 #      positions différentes
    ])
    assert rapport["rejets_par_motif"] == {
        "V1_MMSI_INVALIDE": 1, "V2_MMSI_NON_NAVIRE": 1, "V3_DATE_INVALIDE": 1,
        "V4_POSITION_INVALIDE": 1, "V5_SOG_INVALIDE": 1, "V6_DOUBLON_EXACT": 1,
        "V7_DOUBLON_CONTRADICTOIRE": 2}
    assert len(propres) == 2
    assert rapport["pct_valides"] == pytest.approx(20.0)        # 2 valides sur 10


def test_signalements_et_categories():
    propres, _, _ = run([
        row(status=None, vtype=37.0),                            # F1 + plaisance
        row(t="2025-01-01 00:01:00", status=5.0, sog=3.0),       # F2 : amarré mais en mouvement
        row(t="2025-01-01 00:02:00", status=0.0, sog=3.0),       # cohérent
    ])
    assert propres["flag_status_absent"].tolist() == [True, False, False]
    assert propres["flag_status_incoherent"].tolist() == [False, True, False]
    assert propres["categorie"].tolist() == ["plaisance", "cargo", "cargo"]