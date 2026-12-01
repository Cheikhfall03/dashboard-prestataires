"""Indicateurs de l'onglet Analytique (ADR-0023)."""

import numpy as np
import pandas as pd

REGIONS_AFFICHEES = 5


def _comptes(serie: pd.Series) -> dict[str, int]:
    return {str(k): int(v) for k, v in serie.value_counts().items()}


def reseau(prestataires: pd.DataFrame) -> dict:
    par_region = (
        prestataires.groupby(["pays", "region"]).size().rename("prestataires").reset_index()
    )
    par_region = par_region.sort_values("prestataires", ascending=False)
    return {
        "par_pays": _comptes(prestataires["pays"]),
        "par_type": _comptes(prestataires["type"]),
        "par_region": [
            {"pays": r.pays, "region": r.region, "prestataires": int(r.prestataires)}
            for r in par_region.itertuples()
        ],
    }


def _regions(zones: pd.DataFrame) -> pd.DataFrame:
    regions = zones.groupby(["pays", "region"], as_index=False)[
        ["population", "prestataires"]
    ].sum()
    regions["habitants_par_prestataire"] = regions["population"] / regions["prestataires"].replace(
        0, np.nan
    )
    return regions


def _enregistrements(regions: pd.DataFrame) -> list[dict]:
    return [
        {
            "pays": r.pays,
            "region": r.region,
            "population": int(r.population),
            "prestataires": int(r.prestataires),
            "habitants_par_prestataire": None
            if pd.isna(r.habitants_par_prestataire)
            else float(r.habitants_par_prestataire),
        }
        for r in regions.itertuples()
    ]


def couverture_resume(zones: pd.DataFrame, bornes: list[float]) -> dict:
    """Classes d'habitants par prestataire (sans les départements sans prestataire)."""
    couverts = zones["habitants_par_prestataire"].dropna()
    classes = np.searchsorted(bornes, couverts.to_numpy(), side="right")
    regions = _regions(zones)
    sans = regions["prestataires"] == 0
    moins = pd.concat(
        [
            regions[sans].sort_values("population", ascending=False),
            regions[~sans].sort_values("habitants_par_prestataire", ascending=False),
        ]
    )
    mieux = regions[~sans].sort_values("habitants_par_prestataire")
    return {
        "classes": [int((classes == i).sum()) for i in range(len(bornes) + 1)],
        "sans_prestataire": int((zones["prestataires"] == 0).sum()),
        "population_sans_prestataire": int(
            zones.loc[zones["prestataires"] == 0, "population"].sum()
        ),
        "mediane_habitants_par_prestataire": float(couverts.median()) if len(couverts) else None,
        "regions_moins_couvertes": _enregistrements(moins.head(REGIONS_AFFICHEES)),
        "regions_mieux_couvertes": _enregistrements(mieux.head(REGIONS_AFFICHEES)),
    }


def qualite(lignes: pd.DataFrame) -> dict:
    localisees = lignes[lignes["latitude"].notna()]
    return {
        "par_source": _comptes(lignes["source_coordonnees"].fillna("aucune")),
        "par_controle": _comptes(lignes["controle"].dropna()),
        "confiance_moyenne": float(localisees["confiance_coordonnees"].mean())
        if len(localisees)
        else None,
        "part_concordante": float((localisees["controle"] == "concordant").mean())
        if len(localisees)
        else None,
    }
