import folium
import pandas as pd

zone = pd.read_parquet("data/interim/zone_la_lb_2025-01-01.parquet")
arrets = zone[(zone["sog"] < 0.5) & zone["status"].isin([1, 5])]
couleurs = {1: "red", 5: "green"}          # 1 = au mouillage, 5 = amarré

carte = folium.Map(location=[33.74, -118.23], zoom_start=13, tiles=None)
folium.TileLayer(
    tiles="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
    attr="Esri, Maxar, Earthstar Geographics", name="Satellite").add_to(carte)

folium.Rectangle([[33.60, -118.35], [33.85, -118.05]], color="blue", fill=False).add_to(carte)
for status, groupe in arrets.groupby("status"):
    echantillon = groupe.sample(min(len(groupe), 3000), random_state=0)
    for lat, lon in zip(echantillon["latitude"], echantillon["longitude"]):
        folium.CircleMarker([lat, lon], radius=2, color=couleurs[int(status)],
                            fill=True).add_to(carte)

carte.save("data/reports/carte_arrets.html")
print("Carte : data/reports/carte_arrets.html")