import pandas as pd
import pytest

from prestataires.croisement import croiser, ecarts_fichier

# 0,001 degré de latitude vaut environ 111 m.
DAKAR = (14.7000, -17.4000)


def trouve(ligne, statut, score, source, latitude, longitude=DAKAR[1]) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "statut": statut,
                "score": score,
                "ref": f"{source}:{ligne}",
                "nom_trouve": f"Nom {source}",
                "type": "pharmacie",
                "pays": None,
                "ville": None,
                "adresse": None,
                "latitude": latitude,
                "longitude": longitude,
                "date": "2026-11-17",
            }
        ],
        index=[ligne],
    )


def test_concordant_garde_la_position_osm():
    r = croiser(
        trouve(2, "a_verifier", 85.0, "osm", 14.7000),
        trouve(2, "accepte", 95.0, "google", 14.7009),
    ).loc[2]
    assert (r["statut"], r["ref"], r["controle"]) == ("accepte", "osm:2", "concordant")
    assert (r["latitude"], r["score"]) == (14.7000, 95.0)
    assert r["ecart_km"] == pytest.approx(0.1, abs=0.01)


def test_proche_acceptee_si_une_source_est_sure():
    r = croiser(
        trouve(2, "a_verifier", 85.0, "osm", 14.7000),
        trouve(2, "accepte", 95.0, "google", 14.7050),
    ).loc[2]
    assert (r["statut"], r["ref"], r["controle"]) == ("accepte", "osm:2", "proche")


def test_proche_reste_a_verifier_si_aucune_n_est_sure():
    r = croiser(
        trouve(2, "a_verifier", 85.0, "osm", 14.7000),
        trouve(2, "a_verifier", 80.0, "google", 14.7050),
    ).loc[2]
    assert (r["statut"], r["controle"]) == ("a_verifier", "proche")


def test_divergent_a_verifier_avec_le_meilleur_score():
    r = croiser(
        trouve(2, "accepte", 92.0, "osm", 14.7000),
        trouve(2, "accepte", 97.0, "google", 14.7500),
    ).loc[2]
    assert (r["statut"], r["ref"], r["controle"]) == ("a_verifier", "google:2", "divergent")
    assert r["ecart_km"] == pytest.approx(5.6, abs=0.1)


@pytest.mark.parametrize(
    ("osm", "google", "ref", "controle"),
    [
        (("accepte", 95.0), ("aucun", 30.0), "osm:2", "osm"),
        (("aucun", 20.0), ("accepte", 95.0), "google:2", "google"),
    ],
)
def test_une_seule_source(osm, google, ref, controle):
    r = croiser(trouve(2, *osm, "osm", 14.7), trouve(2, *google, "google", 14.7)).loc[2]
    assert (r["statut"], r["ref"], r["controle"]) == ("accepte", ref, controle)
    assert pd.isna(r["ecart_km"])


def test_aucune_source():
    r = croiser(trouve(2, "aucun", 10.0, "osm", 14.7), trouve(2, "aucun", 20.0, "google", 14.7))
    assert r.loc[2, "statut"] == "aucun"


def test_osm_absent():
    r = croiser(None, trouve(2, "accepte", 95.0, "google", 14.7)).loc[2]
    assert (r["statut"], r["controle"]) == ("accepte", "google")


def lignes_avec_coordonnees(latitude) -> pd.DataFrame:
    return pd.DataFrame({"latitude": [latitude], "longitude": [DAKAR[1]]}, index=[2])


def test_ecart_du_fichier_signale():
    ecarts = ecarts_fichier(
        lignes_avec_coordonnees(14.7270), trouve(2, "accepte", 95.0, "google", 14.7)
    )
    assert ecarts.loc[2] == pytest.approx(3.0, abs=0.05)


@pytest.mark.parametrize(
    ("latitude", "statut"), [(14.7045, "accepte"), (14.7270, "a_verifier"), (None, "accepte")]
)
def test_pas_d_ecart_signale(latitude, statut):
    ecarts = ecarts_fichier(
        lignes_avec_coordonnees(latitude), trouve(2, statut, 95.0, "google", 14.7)
    )
    assert ecarts.empty
