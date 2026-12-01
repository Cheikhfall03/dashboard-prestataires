import pandas as pd
import pandera.errors
import pytest

from prestataires.schema import valider


def prestataires(**changements) -> pd.DataFrame:
    ligne = {
        "id": "base-1",
        "source": "base",
        "nom": "Pharmacie A",
        "type": "pharmacie",
        "secteur": "prive",
        "pays": "SN",
        "region": "Dakar",
        "ville": "Dakar",
        "adresse": None,
        "latitude": 14.69,
        "longitude": -17.44,
        "source_coordonnees": "base",
        "confiance_coordonnees": 0.8,
        "ref_coordonnees": None,
        "date_coordonnees": None,
        "controle": None,
        "ecart_km": None,
    }
    return pd.DataFrame([ligne | changements])


def conventions(id_prestataire: str = "base-1") -> pd.DataFrame:
    return pd.DataFrame(
        [{"id_prestataire": id_prestataire, "assureur": "IPM X", "statut": "actif"}]
    )


def services(code: str = "PH01", id_prestataire: str = "base-1") -> pd.DataFrame:
    return pd.DataFrame([{"id_prestataire": id_prestataire, "code_service": code}])


def test_tables_conformes_acceptees():
    p, c, s = valider(prestataires(), conventions(), services())
    assert len(p) == len(c) == len(s) == 1


def test_coordonnees_vides_acceptees_sans_source():
    p, _, _ = valider(
        prestataires(
            latitude=None, longitude=None, source_coordonnees=None, confiance_coordonnees=None
        ),
        conventions(),
        services(),
    )
    assert p["latitude"].isna().all()


@pytest.mark.parametrize(
    "changements",
    [
        {"type": "hôpital"},
        {"pays": None},
        {"type": None},
        {"secteur": "mixte"},
        {"pays": "ML"},
        {"source": "api"},
        {"nom": ""},
        {"confiance_coordonnees": 1.5},
        {"source_coordonnees": "inconnue"},
    ],
)
def test_valeur_hors_liste_refusee(changements):
    with pytest.raises(pandera.errors.SchemaErrors):
        valider(prestataires(**changements), conventions(), services())


def test_latitude_hors_du_senegal_refusee():
    with pytest.raises(pandera.errors.SchemaErrors):
        valider(prestataires(latitude=5.35, longitude=-4.0), conventions(), services())


def test_meme_point_accepte_en_cote_d_ivoire():
    valider(prestataires(pays="CI", latitude=5.35, longitude=-4.0), conventions(), services())


def test_latitude_et_longitude_inversees_refusees():
    with pytest.raises(pandera.errors.SchemaErrors):
        valider(prestataires(latitude=-17.44, longitude=14.69), conventions(), services())


def test_latitude_sans_longitude_refusee():
    with pytest.raises(pandera.errors.SchemaErrors):
        valider(prestataires(longitude=None), conventions(), services())


def test_coordonnees_sans_source_refusees():
    with pytest.raises(pandera.errors.SchemaErrors):
        valider(prestataires(source_coordonnees=None), conventions(), services())


def test_identifiant_en_double_refuse():
    doublon = pd.concat([prestataires(), prestataires()], ignore_index=True)
    with pytest.raises(pandera.errors.SchemaErrors):
        valider(doublon, conventions(), services())


def test_colonne_en_trop_refusee():
    with pytest.raises(pandera.errors.SchemaErrors):
        valider(prestataires(telephone="77"), conventions(), services())


def test_toutes_les_erreurs_listees_ensemble():
    with pytest.raises(pandera.errors.SchemaErrors) as erreur:
        valider(prestataires(type="x", pays="ML"), conventions(), services())
    assert {"type", "pays"} <= set(erreur.value.failure_cases["column"])


def test_code_service_inconnu_refuse():
    with pytest.raises(pandera.errors.SchemaErrors):
        valider(prestataires(), conventions(), services(code="ZZ99"))


def test_statut_convention_inconnu_refuse():
    c = conventions().assign(statut="undefined")
    with pytest.raises(pandera.errors.SchemaErrors):
        valider(prestataires(), c, services())


def test_convention_d_un_prestataire_inconnu_refusee():
    with pytest.raises(ValueError, match="base-2"):
        valider(prestataires(), conventions("base-2"), services())


def test_service_d_un_prestataire_inconnu_refuse():
    with pytest.raises(ValueError, match="base-2"):
        valider(prestataires(), conventions(), services(id_prestataire="base-2"))
