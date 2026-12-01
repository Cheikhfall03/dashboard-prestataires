import openpyxl
import pandas as pd
import pandera.errors
import pytest

from prestataires.excel import (
    ENTETES,
    creer_modele,
    ecrire_excel,
    erreur_de_fichier,
    erreurs_lisibles,
    lire_excel,
)


def ligne(**changements) -> dict:
    return {"Nom": "Hôpital Alpha", "Type": "Hôpital", "Latitude": 14.66, "Longitude": -17.43} | (
        changements
    )


def ecrire(tmp_path, lignes, nom="import.xlsx"):
    chemin = tmp_path / nom
    pd.DataFrame(lignes).to_excel(chemin, sheet_name="prestataires", index=False)
    return chemin


def test_ligne_complete_lue(tmp_path):
    prestataire = lire_excel(ecrire(tmp_path, [ligne()])).iloc[0]
    assert (prestataire["nom"], prestataire["type"]) == ("Hôpital Alpha", "hopital")
    assert (prestataire["latitude"], prestataire["longitude"]) == (14.66, -17.43)
    assert (prestataire["source_coordonnees"], prestataire["confiance_coordonnees"]) == (
        "excel",
        0.5,
    )
    assert prestataire[["secteur", "pays", "region", "ville", "adresse"]].isna().all()


def test_ville_facultative_lue(tmp_path):
    assert lire_excel(ecrire(tmp_path, [ligne(Ville=" Thiès ")])).iloc[0]["ville"] == "Thiès"


def test_colonnes_en_trop_ignorees(tmp_path):
    df = lire_excel(ecrire(tmp_path, [ligne(Pays="Mali", Secteur="Mixte", Téléphone="77")]))
    assert df.iloc[0][["pays", "secteur"]].isna().all()


def test_fichier_avec_les_noms_seuls(tmp_path):
    df = lire_excel(ecrire(tmp_path, [{"Nom": "Pharmacie A"}, {"Nom": "Clinique B"}]))
    assert df["nom"].tolist() == ["Pharmacie A", "Clinique B"]
    assert df.drop(columns="nom").isna().all().all()


def test_index_au_numero_de_ligne_excel(tmp_path):
    df = lire_excel(ecrire(tmp_path, [{"Nom": "A"}, {"Nom": "B"}]))
    assert df.index.tolist() == [2, 3]


def test_virgule_decimale_lue(tmp_path):
    df = lire_excel(ecrire(tmp_path, [ligne(Latitude="14,66")]))
    assert df.iloc[0]["latitude"] == 14.66


def test_lignes_vides_ignorees(tmp_path):
    vide = dict.fromkeys([*ENTETES, "Ville"])
    assert len(lire_excel(ecrire(tmp_path, [ligne(), vide]))) == 1


def test_colonne_nom_absente_refusee(tmp_path):
    with pytest.raises(ValueError, match="Nom"):
        lire_excel(ecrire(tmp_path, [{"Ville": "Dakar"}]))


def test_erreur_de_fichier():
    assert erreur_de_fichier(ValueError("colonne Nom obligatoire"))["regle"] == (
        "colonne Nom obligatoire"
    )


def test_erreur_rapportee_avec_la_ligne_excel(tmp_path):
    with pytest.raises(pandera.errors.SchemaErrors) as erreur:
        lire_excel(ecrire(tmp_path, [ligne(), ligne(Type="Hopital")]))
    echecs = erreur.value.failure_cases
    assert echecs.loc[echecs["column"] == "type", "index"].tolist() == [3]


@pytest.mark.parametrize(
    ("changements", "colonne", "regle"),
    [
        ({"Type": "Hopital"}, "Type", "valeur hors liste"),
        ({"Nom": None}, "Nom", "valeur obligatoire"),
        ({"Latitude": "abc"}, "Latitude", "nombre attendu"),
        ({"Longitude": None}, None, "latitude et longitude vont ensemble"),
    ],
)
def test_erreurs_lisibles(tmp_path, changements, colonne, regle):
    with pytest.raises(pandera.errors.SchemaErrors) as erreur:
        lire_excel(ecrire(tmp_path, [ligne(), ligne(**changements)]))
    assert {"ligne": 3, "colonne": colonne, "regle": regle} in [
        {k: e[k] for k in ("ligne", "colonne", "regle")} for e in erreurs_lisibles(erreur.value)
    ]


def test_modele_a_les_entetes_et_la_liste_des_types(tmp_path):
    chemin = tmp_path / "modele.xlsx"
    creer_modele(chemin)
    classeur = openpyxl.load_workbook(chemin)
    feuille = classeur["prestataires"]
    assert [cellule.value for cellule in feuille[1]] == list(ENTETES)
    assert len(feuille.data_validations.dataValidation) == 1
    assert "listes" in classeur.sheetnames


def test_modele_rempli_relu(tmp_path):
    chemin = tmp_path / "modele.xlsx"
    creer_modele(chemin)
    classeur = openpyxl.load_workbook(chemin)
    classeur["prestataires"].append(list(ligne().values()))
    classeur.save(chemin)
    assert len(lire_excel(chemin)) == 1


def test_export_relu_a_l_identique(tmp_path):
    avant = lire_excel(
        ecrire(tmp_path, [ligne(Ville="Dakar"), ligne(Nom="Pharmacie B", Type="Pharmacie")])
    )
    chemin = tmp_path / "export.xlsx"
    ecrire_excel(chemin, avant)
    pd.testing.assert_frame_equal(avant, lire_excel(chemin), check_dtype=False)


def test_export_garde_la_liste_des_types(tmp_path):
    chemin = tmp_path / "export.xlsx"
    ecrire_excel(chemin, lire_excel(ecrire(tmp_path, [ligne()])))
    feuille = openpyxl.load_workbook(chemin)["prestataires"]
    assert [cellule.value for cellule in feuille[1]] == [*ENTETES, "Ville"]
    assert len(feuille.data_validations.dataValidation) == 1
