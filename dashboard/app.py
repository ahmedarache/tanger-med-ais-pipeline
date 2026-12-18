import os

import pandas as pd
import requests
import streamlit as st

API_URL = os.getenv("API_URL", "http://localhost:8080")
st.set_page_config(page_title="Trafic maritime AIS", layout="wide")


@st.cache_data(ttl=60)                      # garde les réponses 60 s pour ne pas surcharger l'API
def get(path: str, **params):
    response = requests.get(f"{API_URL}{path}", params=params, timeout=10)
    response.raise_for_status()
    return response.json()


st.title("Trafic maritime AIS : Los Angeles / Long Beach")
st.caption("Prototype sur données publiques NOAA Marine Cadastre. "
           "Résultats non représentatifs de Tanger Med.")

try:
    stats = get("/api/statistics")
    quality = get("/api/quality")[0]
except requests.RequestException as error:
    st.error(f"API indisponible ou aucune donnée chargée : {error}")
    st.stop()

st.subheader(f"Fichier : {stats['source_file']}  ·  {stats['perimetre']}")
c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Données valides", f"{stats['qualite']['pct_valides']} %")
c2.metric("Navires commerciaux", stats["navires_commerciaux"])
c3.metric("Temps à quai", f"{stats['temps_total_a_quai_h']} h")
c4.metric("Temps en mouvement", f"{stats['temps_total_en_mouvement_h']} h")
c5.metric("Temps au mouillage", f"{stats['temps_total_au_mouillage_h']} h")

left, right = st.columns(2)
with left:
    st.markdown("**Top 5 des distances dans la zone (milles nautiques)**")
    top5 = pd.DataFrame(stats["top5_distance"])
    st.bar_chart(top5, x="vessel_name", y="distance_nm", horizontal=True)
with right:
    st.markdown("**Lignes rejetées par motif**")
    rejets = pd.Series(quality["rejets_par_motif"], name="lignes")
    st.bar_chart(rejets, horizontal=True)

st.markdown("**Indicateurs par navire**")
categorie = st.selectbox("Catégorie", ["toutes", "cargo", "tanker", "passagers",
                                       "remorquage", "plaisance", "peche", "autre"])
params = {"limit": 1000} | ({} if categorie == "toutes" else {"categorie": categorie})
navires = pd.DataFrame(get("/api/vessels", **params))
st.dataframe(navires.drop(columns=["source_file"], errors="ignore"), hide_index=True)