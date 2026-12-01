"""Format standard des prestataires (ADR-0005)."""

import pandas as pd
import pandera.pandas as pa
from pandera.typing import Series

TYPES = (
    "pharmacie",
    "clinique",
    "hopital",
    "cabinet_medical",
    "cabinet_dentaire",
    "laboratoire",
    "gynecologie",
    "opticien",
    "pediatrie",
    "radiologie",
    "centre_sante",
    "autre",
)
SECTEURS = ("public", "prive", "inconnu")
SOURCES = ("base", "excel")
SOURCES_COORDONNEES = ("base", "osm", "google", "centre_ville", "excel")
CONTROLES = ("concordant", "proche", "divergent", "osm", "google", "ecart_fichier")
STATUTS_CONVENTION = ("actif", "inactif", "en_attente")
CODES_SERVICES = (
    *("H00", "H01", "H02", "H03"),
    *("SM00", "SM01", "SM02", "SM03"),
    *("O00", "O01", "O02"),
    *("D00", "D01", "D02", "D03"),
    *("R00", "R01", "R02", "R03"),
    *("M00", "M01", "M02", "M03", "M04", "M05"),
    *("P00", "P01", "P02"),
    *("ES00", "ES01"),
    *("PH00", "PH01"),
)
# Rectangle englobant de chaque pays : latitude min, latitude max, longitude min, longitude max.
EMPRISES = {"SN": (12.2, 16.8, -17.6, -11.3), "CI": (4.3, 10.8, -8.7, -2.4)}
PAYS = tuple(EMPRISES)


def dans_le_pays(pays: pd.Series, latitude: pd.Series, longitude: pd.Series) -> pd.Series:
    """Vrai si le point tombe dans le rectangle englobant de son pays ; faux s'il est vide."""
    bornes = pd.DataFrame(
        [EMPRISES.get(code, (float("nan"),) * 4) for code in pays],
        columns=["lat_min", "lat_max", "lon_min", "lon_max"],
        index=pays.index,
    )
    return latitude.between(bornes["lat_min"], bornes["lat_max"]) & longitude.between(
        bornes["lon_min"], bornes["lon_max"]
    )


class ACompleter(pa.DataFrameModel):
    """Fichier importé avant géocodage : seul le nom est obligatoire (ADR-0010)."""

    nom: Series[str] = pa.Field(str_length={"min_value": 1})
    type: Series[str] = pa.Field(isin=TYPES, nullable=True)
    secteur: Series[str] = pa.Field(isin=SECTEURS, nullable=True)
    pays: Series[str] = pa.Field(isin=PAYS, nullable=True)
    region: Series[str] = pa.Field(nullable=True)
    ville: Series[str] = pa.Field(nullable=True)
    adresse: Series[str] = pa.Field(nullable=True)
    latitude: Series[float] = pa.Field(nullable=True)
    longitude: Series[float] = pa.Field(nullable=True)
    source_coordonnees: Series[str] = pa.Field(isin=SOURCES_COORDONNEES, nullable=True)
    confiance_coordonnees: Series[float] = pa.Field(ge=0, le=1, nullable=True)
    ref_coordonnees: Series[str] = pa.Field(nullable=True)
    date_coordonnees: Series[str] = pa.Field(nullable=True)
    controle: Series[str] = pa.Field(isin=CONTROLES, nullable=True)
    ecart_km: Series[float] = pa.Field(ge=0, nullable=True)

    class Config:
        strict = True
        coerce = True

    @pa.dataframe_check
    def coordonnees_completes_ou_vides(cls, df: pd.DataFrame) -> pd.Series:
        colonnes = ["latitude", "longitude", "source_coordonnees", "confiance_coordonnees"]
        renseignees = df[colonnes].notna()
        return renseignees.all(axis=1) | ~renseignees.any(axis=1)

    @pa.dataframe_check
    def coordonnees_dans_le_pays(cls, df: pd.DataFrame) -> pd.Series:
        a_verifier = df["latitude"].notna() & df["pays"].notna()
        return ~a_verifier | dans_le_pays(df["pays"], df["latitude"], df["longitude"])


class Prestataires(ACompleter):
    id: Series[str] = pa.Field(unique=True)
    source: Series[str] = pa.Field(isin=SOURCES)
    type: Series[str] = pa.Field(isin=TYPES)
    secteur: Series[str] = pa.Field(isin=SECTEURS)
    pays: Series[str] = pa.Field(isin=PAYS)


class Conventions(pa.DataFrameModel):
    id_prestataire: Series[str]
    assureur: Series[str] = pa.Field(str_length={"min_value": 1})
    statut: Series[str] = pa.Field(isin=STATUTS_CONVENTION)

    class Config:
        strict = True
        coerce = True
        unique = ["id_prestataire", "assureur"]


class Services(pa.DataFrameModel):
    id_prestataire: Series[str]
    code_service: Series[str] = pa.Field(isin=CODES_SERVICES)

    class Config:
        strict = True
        coerce = True
        unique = ["id_prestataire", "code_service"]


def valider(
    prestataires: pd.DataFrame, conventions: pd.DataFrame, services: pd.DataFrame
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Vérifie les trois tables ; lève SchemaErrors avec toutes les erreurs d'une table."""
    prestataires = Prestataires.validate(prestataires, lazy=True)
    conventions = Conventions.validate(conventions, lazy=True)
    services = Services.validate(services, lazy=True)
    ids = set(prestataires["id"])
    for nom, table in (("conventions", conventions), ("services", services)):
        orphelins = sorted(set(table["id_prestataire"]) - ids)
        if orphelins:
            raise ValueError(f"{nom} : prestataires inconnus {orphelins}")
    return prestataires, conventions, services
