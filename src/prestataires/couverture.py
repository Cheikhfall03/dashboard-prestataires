"""Couverture des prestataires par département (ADR-0018).

Références : uv run python -m prestataires.couverture
"""

import io
import zipfile
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
import rasterio.mask
import requests

from prestataires.decoupage import decouper_abidjan, nommer, telecharger_communes

CLIENT = {"User-Agent": "dashboard-prestataires/0.1"}
HDX = "https://data.humdata.org/api/3/action/package_show?id={jeu}"
LIMITES_OCHA = {
    "SN": ("cod-ab-sen", "sen_admin_boundaries.geojson.zip", "sen_admin2.geojson"),
    "CI": ("cod-ab-civ", "civ_admin_boundaries.geojson.zip", "civ_admin2.geojson"),
}
WORLDPOP = (
    "https://data.worldpop.org/GIS/Population/Global_2015_2030/R2025A/2025/{iso3}/v1/100m/"
    "constrained/{iso}_pop_2025_CN_100m_R2025A_v1.tif"
)
ISO3 = {"SN": "SEN", "CI": "CIV"}
# Classes d'habitants par prestataire, communes à la carte et à l'analytique.
BORNES_HABITANTS = [25_000, 50_000, 100_000, 250_000]
INTERIM = Path("data/interim")


def population_par_zone(zones: gpd.GeoDataFrame, raster: Path) -> pd.Series:
    """Somme des cellules dont le centre tombe dans chaque zone, sans les cellules vides."""
    with rasterio.open(raster) as source:
        zones = zones.to_crs(source.crs)
        sommes = {}
        for index, geometrie in zones.geometry.items():
            valeurs, _ = rasterio.mask.mask(source, [geometrie], crop=True, filled=False)
            sommes[index] = float(valeurs.sum())
    return pd.Series(sommes)


def regions(zones: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Zones réunies par région, au format des départements (niveau « region »)."""
    reunies = zones.dissolve(
        by=["pays", "region"], aggfunc={"population": "sum", "district": "first"}
    ).reset_index()
    return reunies.assign(
        code=reunies["pays"] + ":" + reunies["region"],
        departement=reunies["region"],
        niveau="region",
    )


def bornes_quintiles(habitants_par_prestataire: pd.Series) -> list[int]:
    """Bornes des cinq classes, à deux chiffres significatifs, croissantes et sans doublon."""
    valeurs = habitants_par_prestataire.dropna()
    if valeurs.empty:
        return []
    bornes = np.quantile(valeurs, [0.2, 0.4, 0.6, 0.8])
    arrondies = [int(round(b, 1 - int(np.floor(np.log10(b))))) for b in bornes]
    return sorted(set(arrondies))


def couverture(
    prestataires: pd.DataFrame, departements: gpd.GeoDataFrame, type: str | None = None
) -> gpd.GeoDataFrame:
    """Indicateurs par département et rang de prospection (1 = à prospecter en premier)."""
    localises = prestataires.dropna(subset=["latitude", "longitude"])
    if type:
        localises = localises[localises["type"] == type]
    points = gpd.GeoDataFrame(
        geometry=gpd.points_from_xy(localises["longitude"], localises["latitude"]),
        index=localises.index,
        crs="EPSG:4326",
    )
    comptes = points.sjoin(departements[["code", "geometry"]], predicate="within")["code"]
    lignes = comptes.groupby(comptes).groups

    resultat = departements.copy()
    resultat["prestataires"] = resultat["code"].map(comptes.value_counts()).fillna(0).astype(int)
    resultat["lignes"] = [sorted(lignes.get(code, [])) for code in resultat["code"]]
    resultat["habitants_par_prestataire"] = resultat["population"] / resultat[
        "prestataires"
    ].replace(0, np.nan)
    resultat["pour_100k"] = resultat["prestataires"] / resultat["population"] * 100_000

    sans_prestataire = resultat["prestataires"] == 0
    cle = resultat["habitants_par_prestataire"].where(~sans_prestataire, resultat["population"])
    ordre = pd.DataFrame({"sans": sans_prestataire, "cle": cle}).sort_values(
        ["sans", "cle"], ascending=False
    )
    resultat["rang"] = pd.Series(range(1, len(ordre) + 1), index=ordre.index)
    return resultat


def _telecharger(url: str) -> bytes:
    reponse = requests.get(url, headers=CLIENT, timeout=600)
    reponse.raise_for_status()
    return reponse.content


def _lire(zip_: zipfile.ZipFile, fichier: str) -> gpd.GeoDataFrame:
    chemin = next(n for n in zip_.namelist() if n.endswith(fichier))
    return gpd.read_file(io.BytesIO(zip_.read(chemin)))


def telecharger_departements() -> tuple[gpd.GeoDataFrame, gpd.GeoDataFrame]:
    """Départements des deux pays et sous-préfectures de Côte d'Ivoire."""
    morceaux = []
    for pays, (jeu, archive, fichier) in LIMITES_OCHA.items():
        meta = requests.get(HDX.format(jeu=jeu), headers=CLIENT, timeout=60)
        meta.raise_for_status()
        url = next(r["url"] for r in meta.json()["result"]["resources"] if r["name"] == archive)
        with zipfile.ZipFile(io.BytesIO(_telecharger(url))) as zip_:
            limites = _lire(zip_, fichier)
            if pays == "CI":
                sous_prefectures = _lire(zip_, "civ_admin3.geojson").rename(
                    columns={"adm3_pcode": "code", "adm3_name": "nom", "adm2_name": "departement"}
                )[["code", "nom", "departement", "geometry"]]
        morceaux.append(
            limites.rename(
                columns={"adm2_pcode": "code", "adm2_name": "departement", "adm1_name": "region"}
            )[["code", "departement", "region", "geometry"]].assign(pays=pays)
        )
    departements = gpd.GeoDataFrame(pd.concat(morceaux, ignore_index=True), crs="EPSG:4326")
    return departements, sous_prefectures


def main() -> None:
    departements, sous_prefectures = telecharger_departements()
    departements = decouper_abidjan(nommer(departements), sous_prefectures, telecharger_communes())
    departements["population"] = np.nan
    for pays, iso3 in ISO3.items():
        raster = INTERIM / f"worldpop_{pays}_2025.tif"
        if not raster.exists():
            raster.write_bytes(_telecharger(WORLDPOP.format(iso3=iso3, iso=iso3.lower())))
        du_pays = departements["pays"] == pays
        departements.loc[du_pays, "population"] = population_par_zone(departements[du_pays], raster)
    chemin = INTERIM / "departements.parquet"
    departements.to_parquet(chemin)
    resume = departements.groupby("pays").agg(n=("code", "size"), population=("population", "sum"))
    print(f"{chemin} :\n{resume.round(0).to_string()}")


if __name__ == "__main__":
    main()
