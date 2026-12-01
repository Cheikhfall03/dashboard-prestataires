"""Distances et rattachement administratif des points (ADR-0013, ADR-0018)."""

import geopandas as gpd
import numpy as np
import pandas as pd

from prestataires.osm import normaliser

RAYON_TERRE_KM = 6371.0
RAYON_VILLE_KM = 20
RAYON_VILLAGE_KM = 5
# Deux localités du même nom plus proches que cela sont un doublon OSM.
RAYON_DOUBLON_KM = 10


def haversine_km(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    a = (
        np.sin((lat2 - lat1) / 2) ** 2
        + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    )
    return 2 * RAYON_TERRE_KM * np.arcsin(np.sqrt(a))


def villes_les_plus_proches(
    latitude: pd.Series, longitude: pd.Series, localites: pd.DataFrame
) -> pd.Series:
    villes = localites["place"].isin(["city", "town"]).to_numpy()
    noms = localites["nom"].to_numpy()
    resultat = pd.Series(pd.NA, index=latitude.index, dtype="string")
    for index, lat, lon in zip(latitude.index, latitude, longitude, strict=True):
        if pd.isna(lat) or pd.isna(lon):
            continue
        distances = haversine_km(lat, lon, localites["latitude"], localites["longitude"])
        distances = np.asarray(distances)
        for masque, rayon in ((villes, RAYON_VILLE_KM), (~villes, RAYON_VILLAGE_KM)):
            proches = np.where(masque & (distances <= rayon))[0]
            if len(proches):
                resultat[index] = noms[proches[np.argmin(distances[proches])]]
                break
    return resultat


def centres_villes(villes: pd.Series, pays: pd.Series, localites: pd.DataFrame) -> pd.DataFrame:
    """Position de la localité du même nom ; vide si inconnue ou si des homonymes sont éloignés."""
    noms = localites["nom"].map(normaliser)
    grandes = localites["place"].isin(["city", "town"])
    resultat = pd.DataFrame(np.nan, index=villes.index, columns=["latitude", "longitude"])
    for index, ville, code in zip(villes.index, villes, pays, strict=True):
        if pd.isna(ville):
            continue
        candidats = noms == normaliser(ville)
        if pd.notna(code):
            candidats &= localites["pays"] == code
        if (candidats & grandes).any():
            candidats &= grandes
        positions = localites.loc[candidats, ["latitude", "longitude"]]
        if positions.empty:
            continue
        ecarts = haversine_km(
            positions["latitude"].iloc[0],
            positions["longitude"].iloc[0],
            positions["latitude"],
            positions["longitude"],
        )
        if ecarts.max() <= RAYON_DOUBLON_KM:
            resultat.loc[index] = positions.mean()
    return resultat


def regions(latitude: pd.Series, longitude: pd.Series, limites: gpd.GeoDataFrame) -> pd.DataFrame:
    points = gpd.GeoDataFrame(
        index=latitude.index, geometry=gpd.points_from_xy(longitude, latitude), crs="EPSG:4326"
    )
    jointure = points.sjoin(limites[["pays", "region", "geometry"]], how="left", predicate="within")
    jointure = jointure[~jointure.index.duplicated()]
    return jointure[["pays", "region"]]


def completer_admin(
    df: pd.DataFrame, limites: gpd.GeoDataFrame, localites: pd.DataFrame
) -> pd.DataFrame:
    df = df.copy()
    trouves = regions(df["latitude"], df["longitude"], limites)
    for champ in ("pays", "region"):
        df[champ] = df[champ].fillna(trouves[champ])
    df["ville"] = df["ville"].fillna(
        villes_les_plus_proches(df["latitude"], df["longitude"], localites)
    )
    return df
