"""Extraction des prestataires conventionnés de la base taneldb6 (ADR-0008).

Usage : uv run --env-file .env python -m prestataires.extraction
"""

import os
from pathlib import Path

import pandas as pd
import sqlalchemy as sa

from prestataires.excel import ecrire_excel
from prestataires.schema import CODES_SERVICES, PAYS, dans_le_pays, valider

COLONNES = {
    "team": ["id", "name", "team_type", "governance", "city", "lat", "longi"],
    "address": [
        *("id", "owner_type", "owner_id", "region_id"),
        *("city", "address_line", "latitude", "longitude"),
    ],
    "region": ["id", "name", "country_id"],
    "country": ["id", "code"],
    "partnership": ["team_id", "ipm_id", "status"],
    "insurer": ["id", "name"],
    "prestataire_category": ["prestataire_id", "acte_category_id", "status"],
    "acte_category": ["id", "code"],
}
# Correspondance donnée par l'équipe de développement : un code et son opposé ont le même type.
TYPES_PAR_CODE = {
    1: "pharmacie",
    3: "clinique",
    4: "hopital",
    5: "cabinet_dentaire",
    6: "laboratoire",
    7: "gynecologie",
    8: "opticien",
    9: "pediatrie",
    10: "radiologie",
    11: "cabinet_medical",
    12: "centre_sante",
}
CODE_ASSUREUR = 2
SECTEURS = {"public": "public", "private": "prive"}
STATUTS = {"actif": "actif", "en attente": "en_attente", "inactif": "inactif"}
PRIORITE_STATUT = {"actif": 0, "en_attente": 1, "inactif": 2}
# Coordonnées de la base pas encore contrôlées avec Google Places (ADR-0003).
CONFIANCE_BASE = 0.5
PROPRIETAIRE_EQUIPE = "App\\Entity\\Team"


def lire_tables(url: str) -> dict[str, pd.DataFrame]:
    with sa.create_engine(url).connect() as connexion:
        return {
            table: pd.read_sql(f"SELECT {', '.join(colonnes)} FROM {table}", connexion)
            for table, colonnes in COLONNES.items()
        }


def _nombre(valeurs: pd.Series) -> pd.Series:
    texte = valeurs.astype("string").str.strip().str.replace(",", ".")
    return pd.to_numeric(texte, errors="coerce").astype(float)


def _identifiant(ids: pd.Series) -> pd.Series:
    return "base-" + ids.astype("int64").astype(str)


def _prestataires(tables: dict[str, pd.DataFrame], conventionnes: pd.Series) -> pd.DataFrame:
    teams = tables["team"]
    teams = teams[teams["id"].isin(conventionnes) & (teams["team_type"].abs() != CODE_ASSUREUR)]

    adresses = tables["address"]
    adresses = (
        adresses[adresses["owner_type"] == PROPRIETAIRE_EQUIPE]
        .sort_values("id")
        .drop_duplicates("owner_id")
    )
    regions = tables["region"].merge(
        tables["country"], left_on="country_id", right_on="id", suffixes=("", "_pays")
    )
    adresses = adresses.merge(
        regions[["id", "name", "code"]], left_on="region_id", right_on="id", suffixes=("", "_r")
    )
    df = teams.merge(adresses, left_on="id", right_on="owner_id", suffixes=("", "_adresse"))
    df = df[df["code"].isin(PAYS)].reset_index(drop=True)

    lat_adresse, lon_adresse = _nombre(df["latitude"]), _nombre(df["longitude"])
    adresse_renseignee = lat_adresse.notna() & lon_adresse.notna()
    latitude = lat_adresse.where(adresse_renseignee, _nombre(df["lat"]))
    longitude = lon_adresse.where(adresse_renseignee, _nombre(df["longi"]))
    valide = dans_le_pays(df["code"], latitude, longitude)

    return pd.DataFrame(
        {
            "id": _identifiant(df["id"]),
            "source": "base",
            "nom": df["name"],
            "type": df["team_type"].abs().map(TYPES_PAR_CODE).fillna("autre"),
            "secteur": df["governance"].map(SECTEURS).fillna("inconnu"),
            "pays": df["code"],
            "region": df["name_adresse"],
            "ville": df["city_adresse"],
            "adresse": df["address_line"],
            "latitude": latitude.where(valide),
            "longitude": longitude.where(valide),
            "source_coordonnees": pd.Series("base", index=df.index).where(valide),
            "confiance_coordonnees": pd.Series(CONFIANCE_BASE, index=df.index).where(valide),
            "ref_coordonnees": None,
            "date_coordonnees": None,
            "controle": None,
            "ecart_km": None,
        }
    )


def vers_format_standard(
    tables: dict[str, pd.DataFrame],
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    partenariats = (
        tables["partnership"]
        .assign(statut=lambda d: d["status"].map(STATUTS))
        .dropna(subset=["statut", "team_id", "ipm_id"])
    )
    conventionnes = partenariats.loc[partenariats["statut"] == "actif", "team_id"]
    prestataires = _prestataires(tables, conventionnes)
    retenus = prestataires["id"]

    partenariats = partenariats.merge(tables["insurer"], left_on="ipm_id", right_on="id")
    partenariats = (
        partenariats.assign(id_prestataire=_identifiant(partenariats["team_id"]))
        .loc[lambda d: d["id_prestataire"].isin(retenus)]
        .sort_values("statut", key=lambda s: s.map(PRIORITE_STATUT))
        .drop_duplicates(["id_prestataire", "name"])
    )
    conventions = partenariats.rename(columns={"name": "assureur"})[
        ["id_prestataire", "assureur", "statut"]
    ]

    categories = tables["prestataire_category"]
    categories = categories[categories["status"] == "actif"].merge(
        tables["acte_category"], left_on="acte_category_id", right_on="id"
    )
    services = (
        categories.assign(id_prestataire=_identifiant(categories["prestataire_id"]))
        .loc[lambda d: d["id_prestataire"].isin(retenus) & d["code"].isin(CODES_SERVICES)]
        .rename(columns={"code": "code_service"})[["id_prestataire", "code_service"]]
        .drop_duplicates()
    )

    return valider(
        prestataires,
        conventions.reset_index(drop=True),
        services.reset_index(drop=True),
    )


def main() -> None:
    tables = vers_format_standard(lire_tables(os.environ["TANELDB_URL"]))
    dossier = Path("data/processed")
    for nom, table in zip(("prestataires", "conventions", "services"), tables, strict=True):
        table.to_parquet(dossier / f"{nom}.parquet", index=False)
        print(f"{nom} : {len(table)} lignes")
    ecrire_excel(dossier / "prestataires_base.xlsx", tables[0])


if __name__ == "__main__":
    main()
