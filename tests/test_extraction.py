import pandas as pd
import pytest

from prestataires.extraction import vers_format_standard

EQUIPE = "App\\Entity\\Team"


def equipe(**changements) -> dict:
    return {
        "id": 1,
        "name": "Pharmacie A",
        "team_type": -1,
        "governance": "private",
        "city": "Dakar",
        "lat": "14.69",
        "longi": "-17.44",
    } | changements


def adresse(**changements) -> dict:
    return {
        "id": 10,
        "owner_type": EQUIPE,
        "owner_id": 1,
        "region_id": 1,
        "city": "Dakar",
        "address_line": "Rue 1",
        "latitude": "14.69",
        "longitude": "-17.44",
    } | changements


def tables(teams=None, adresses=None, partenariats=None, categories=None) -> dict:
    return {
        "team": pd.DataFrame(teams or [equipe()]),
        "address": pd.DataFrame(adresses or [adresse()]),
        "region": pd.DataFrame(
            [
                {"id": 1, "name": "Dakar", "country_id": 1},
                {"id": 2, "name": "Abidjan", "country_id": 2},
                {"id": 3, "name": "Bamako", "country_id": 3},
            ]
        ),
        "country": pd.DataFrame(
            [{"id": 1, "code": "SN"}, {"id": 2, "code": "CI"}, {"id": 3, "code": "ML"}]
        ),
        "partnership": pd.DataFrame(
            partenariats or [{"team_id": 1, "ipm_id": 100, "status": "actif"}]
        ),
        "insurer": pd.DataFrame([{"id": 100, "name": "IPM X"}, {"id": 101, "name": "IPM Y"}]),
        "prestataire_category": pd.DataFrame(
            categories or [{"prestataire_id": 1, "acte_category_id": 30, "status": "actif"}]
        ),
        "acte_category": pd.DataFrame([{"id": 30, "code": "PH01"}, {"id": 6, "code": "SM01"}]),
    }


def test_prestataire_conventionne_au_format_standard():
    p, c, s = vers_format_standard(tables())
    ligne = p.iloc[0]
    assert ligne["id"] == "base-1"
    assert (ligne["source"], ligne["type"], ligne["secteur"]) == ("base", "pharmacie", "prive")
    assert (ligne["pays"], ligne["region"], ligne["ville"]) == ("SN", "Dakar", "Dakar")
    assert (ligne["latitude"], ligne["longitude"]) == (14.69, -17.44)
    assert ligne["source_coordonnees"] == "base"
    assert c.to_dict("records") == [
        {"id_prestataire": "base-1", "assureur": "IPM X", "statut": "actif"}
    ]
    assert s.to_dict("records") == [{"id_prestataire": "base-1", "code_service": "PH01"}]


def test_sans_convention_active_exclu():
    p, c, s = vers_format_standard(
        tables(partenariats=[{"team_id": 1, "ipm_id": 100, "status": "inactif"}])
    )
    assert p.empty and c.empty and s.empty


def test_assureur_exclu():
    p, _, _ = vers_format_standard(tables(teams=[equipe(team_type=-2)]))
    assert p.empty


def test_pays_hors_perimetre_exclu():
    p, _, _ = vers_format_standard(tables(adresses=[adresse(region_id=3)]))
    assert p.empty


@pytest.mark.parametrize(
    ("team_type", "attendu"),
    [(-1, "pharmacie"), (1, "pharmacie"), (-10, "radiologie"), (12, "centre_sante"), (22, "autre")],
)
def test_type_selon_team_type(team_type, attendu):
    p, _, _ = vers_format_standard(tables(teams=[equipe(team_type=team_type)]))
    assert p.iloc[0]["type"] == attendu


@pytest.mark.parametrize(
    ("governance", "attendu"), [("public", "public"), ("private", "prive"), (None, "inconnu")]
)
def test_secteur_selon_governance(governance, attendu):
    p, _, _ = vers_format_standard(tables(teams=[equipe(governance=governance)]))
    assert p.iloc[0]["secteur"] == attendu


def test_virgule_decimale_lue():
    p, _, _ = vers_format_standard(tables(adresses=[adresse(latitude="14,69")]))
    assert p.iloc[0]["latitude"] == 14.69


def test_coordonnees_de_team_si_adresse_vide():
    p, _, _ = vers_format_standard(tables(adresses=[adresse(latitude="", longitude=None)]))
    assert (p.iloc[0]["latitude"], p.iloc[0]["longitude"]) == (14.69, -17.44)


@pytest.mark.parametrize(
    ("latitude", "longitude"), [("-17.44", "14.69"), ("0", "0"), ("5.35", "-4.0"), ("abc", "1")]
)
def test_coordonnees_invalides_videes(latitude, longitude):
    p, _, _ = vers_format_standard(
        tables(
            teams=[equipe(lat=latitude, longi=longitude)],
            adresses=[adresse(latitude=latitude, longitude=longitude)],
        )
    )
    ligne = p.iloc[0]
    assert pd.isna(ligne["latitude"]) and pd.isna(ligne["longitude"])
    assert pd.isna(ligne["source_coordonnees"]) and pd.isna(ligne["confiance_coordonnees"])


def test_adresse_d_un_autre_proprietaire_ignoree():
    p, _, _ = vers_format_standard(
        tables(
            adresses=[adresse(), adresse(id=11, owner_type="App\\Entity\\Supplier", region_id=2)]
        )
    )
    assert len(p) == 1 and p.iloc[0]["pays"] == "SN"


def test_statuts_de_convention_convertis():
    _, c, _ = vers_format_standard(
        tables(
            partenariats=[
                {"team_id": 1, "ipm_id": 100, "status": "actif"},
                {"team_id": 1, "ipm_id": 101, "status": "en attente"},
                {"team_id": 1, "ipm_id": 101, "status": "undefined"},
            ]
        )
    )
    assert sorted(c["statut"]) == ["actif", "en_attente"]


def test_convention_en_double_garde_le_statut_actif():
    _, c, _ = vers_format_standard(
        tables(
            partenariats=[
                {"team_id": 1, "ipm_id": 100, "status": "inactif"},
                {"team_id": 1, "ipm_id": 100, "status": "actif"},
            ]
        )
    )
    assert c["statut"].tolist() == ["actif"]


def test_services_actifs_sans_doublon():
    _, _, s = vers_format_standard(
        tables(
            categories=[
                {"prestataire_id": 1, "acte_category_id": 30, "status": "actif"},
                {"prestataire_id": 1, "acte_category_id": 30, "status": "actif"},
                {"prestataire_id": 1, "acte_category_id": 6, "status": "inactif"},
            ]
        )
    )
    assert s["code_service"].tolist() == ["PH01"]
