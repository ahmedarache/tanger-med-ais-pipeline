import pandas as pd
import pytest

from processing.analytics import vessel_stats


def points(mmsi, rows):
    """Construit des points AIS à partir de (minute, latitude, vitesse, statut)."""
    return pd.DataFrame([
        {"mmsi": mmsi, "base_date_time": pd.Timestamp("2025-01-01") + pd.Timedelta(minutes=m),
         "latitude": lat, "longitude": -118.2, "sog": sog, "status": status,
         "vessel_name": "TEST", "categorie": "cargo"}
        for m, lat, sog, status in rows])


def test_distance_et_temps_d_un_navire():
    stats = vessel_stats(points("367000001", [
        (0,  33.60, 10.0, 0.0),
        (10, 33.70, 10.0, 0.0),
        (20, 33.80,  0.0, 5.0),
        (60, 33.80,  0.0, 5.0),
        (65, 33.80,  0.0, 5.0),
    ])).iloc[0]
    assert stats["nb_points"] == 5
    assert stats["distance_nm"] == pytest.approx(12.0, rel=0.01)
    assert stats["temps_mouvement_h"] == pytest.approx(20 / 60, abs=1e-3)
    assert stats["temps_non_observe_h"] == pytest.approx(40 / 60, abs=1e-3)
    assert stats["temps_a_quai_h"] == pytest.approx(5 / 60, abs=1e-3)
    assert stats["temps_mouillage_h"] == 0


def test_saut_gps_exclu_de_la_distance():
    stats = vessel_stats(points("367000002", [
        (0, 33.0, 10.0, 0.0),
        (1, 34.0, 10.0, 0.0),     # 60 milles en 1 minute : impossible (C3)
    ])).iloc[0]
    assert stats["distance_nm"] == 0