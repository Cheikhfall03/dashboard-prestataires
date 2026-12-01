import numpy as np
import pandas as pd
import pytest

from prestataires.analytique import couverture_resume, qualite, reseau


def prestataires(*lignes) -> pd.DataFrame:
    return pd.DataFrame(lignes, columns=["pays", "region", "type"])


def test_reseau_par_pays_type_et_region():
    r = reseau(
        prestataires(
            ("SN", "Dakar", "pharmacie"),
            ("SN", "Dakar", "clinique"),
            ("SN", "Thiès", "pharmacie"),
            ("CI", "Abidjan", "pharmacie"),
        )
    )
    assert r["par_pays"] == {"SN": 3, "CI": 1}
    assert r["par_type"] == {"pharmacie": 3, "clinique": 1}
    assert r["par_region"][0] == {"pays": "SN", "region": "Dakar", "prestataires": 2}


def zones(*lignes) -> pd.DataFrame:
    df = pd.DataFrame(lignes, columns=["pays", "region", "population", "prestataires"])
    df["habitants_par_prestataire"] = df["population"] / df["prestataires"].replace(0, np.nan)
    return df


def test_classes_de_couverture():
    r = couverture_resume(
        zones(
            ("SN", "A", 20_000, 1),
            ("SN", "A", 60_000, 1),
            ("SN", "B", 300_000, 1),
            ("SN", "B", 500_000, 0),
        ),
        [25_000, 50_000, 100_000, 250_000],
    )
    assert r["classes"] == [1, 0, 1, 0, 1]
    assert r["sans_prestataire"] == 1
    assert r["population_sans_prestataire"] == 500_000
    assert r["mediane_habitants_par_prestataire"] == 60_000


def test_regions_moins_et_mieux_couvertes():
    r = couverture_resume(
        zones(
            ("SN", "A", 20_000, 2),
            ("SN", "B", 900_000, 3),
            ("SN", "C", 400_000, 0),
        ),
        [25_000],
    )
    assert [x["region"] for x in r["regions_moins_couvertes"]] == ["C", "B", "A"]
    assert r["regions_moins_couvertes"][0]["habitants_par_prestataire"] is None
    assert [x["region"] for x in r["regions_mieux_couvertes"]] == ["A", "B"]
    assert r["regions_mieux_couvertes"][0]["habitants_par_prestataire"] == 10_000


def test_qualite():
    lignes = pd.DataFrame(
        {
            "latitude": [14.7, 14.8, 14.9, None],
            "source_coordonnees": ["excel", "osm", "osm", None],
            "confiance_coordonnees": [0.5, 1.0, 0.9, None],
            "controle": ["ecart_fichier", "concordant", None, None],
        }
    )
    q = qualite(lignes)
    assert q["par_source"] == {"excel": 1, "osm": 2, "aucune": 1}
    assert q["par_controle"] == {"ecart_fichier": 1, "concordant": 1}
    assert q["confiance_moyenne"] == pytest.approx(0.8)
    assert q["part_concordante"] == pytest.approx(1 / 3)
