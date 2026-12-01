"""Fichier Excel d'import des prestataires : modèle, lecture et export (ADR-0007, ADR-0017)."""

from pathlib import Path

import pandas as pd
import pandera.errors
from openpyxl import Workbook
from openpyxl.utils import get_column_letter, quote_sheetname
from openpyxl.worksheet.datavalidation import DataValidation

from prestataires import libelles
from prestataires.schema import ACompleter

ENTETES = {"Nom": "nom", "Type": "type", "Latitude": "latitude", "Longitude": "longitude"}
LUES = ENTETES | {"Ville": "ville"}
# Préfixe du nom de la vérification pandera → règle affichée.
REGLES = [
    ("isin", "valeur hors liste"),
    ("not_nullable", "valeur obligatoire"),
    ("str_length", "valeur obligatoire"),
    ("coerce_dtype", "nombre attendu"),
    ("dtype", "nombre attendu"),
    ("coordonnees_completes_ou_vides", "latitude et longitude vont ensemble"),
]
REGLES_DE_LIGNE = {"latitude et longitude vont ensemble"}
LISTES = {"Type": libelles.TYPES}
CONFIANCE_EXCEL = 0.5
# Première ligne de données dans Excel : la ligne 1 porte les en-têtes.
DECALAGE_LIGNE = 2
LIGNES_DU_MODELE = 2000


def _modele(entetes: list[str], derniere_ligne: int = LIGNES_DU_MODELE) -> Workbook:
    classeur = Workbook()
    feuille = classeur.active
    feuille.title = "prestataires"
    feuille.append(entetes)
    listes = classeur.create_sheet("listes")

    for numero, (entete, valeurs) in enumerate(LISTES.items(), start=1):
        listes.cell(1, numero, entete)
        for rang, libelle in enumerate(valeurs.values(), start=2):
            listes.cell(rang, numero, libelle)
        lettre = get_column_letter(numero)
        plage = f"{quote_sheetname('listes')}!${lettre}$2:${lettre}${len(valeurs) + 1}"
        validation = DataValidation(type="list", formula1=plage, allow_blank=True)
        feuille.add_data_validation(validation)
        colonne = get_column_letter(entetes.index(entete) + 1)
        validation.add(f"{colonne}2:{colonne}{derniere_ligne}")

    return classeur


def creer_modele(chemin: Path) -> None:
    _modele(list(ENTETES)).save(chemin)


def ecrire_excel(
    chemin: Path, prestataires: pd.DataFrame, supplementaires: pd.DataFrame | None = None
) -> None:
    lignes = pd.DataFrame(
        {
            "Nom": prestataires["nom"],
            "Type": prestataires["type"].map(libelles.TYPES),
            "Latitude": prestataires["latitude"],
            "Longitude": prestataires["longitude"],
            "Ville": prestataires["ville"],
        }
    )
    if supplementaires is not None:
        lignes = lignes.join(supplementaires)
    # Le modèle est construit en mémoire : openpyxl perd les listes d'un fichier rouvert.
    classeur = _modele(list(lignes.columns), max(LIGNES_DU_MODELE, len(lignes) + 1))
    feuille = classeur["prestataires"]
    for valeurs in lignes.itertuples(index=False):
        feuille.append([None if pd.isna(valeur) else valeur for valeur in valeurs])
    classeur.save(chemin)


def _texte(valeurs: pd.Series) -> pd.Series:
    return valeurs.astype("string").str.strip().replace("", pd.NA)


def _en_codes(valeurs: pd.Series, libelles_par_code: dict[str, str]) -> pd.Series:
    """Libellé connu → code ; valeur inconnue gardée telle quelle pour que le schéma la signale."""
    texte = _texte(valeurs)
    return texte.map({libelle: code for code, libelle in libelles_par_code.items()}).fillna(texte)


def _coordonnee(valeurs: pd.Series) -> pd.Series:
    texte = _texte(valeurs).str.replace(",", ".")
    nombres = pd.to_numeric(texte, errors="coerce").astype(float)
    return nombres.astype(object).where(nombres.notna() | texte.isna(), texte)


def lire_excel(chemin: Path) -> pd.DataFrame:
    """Lit la feuille `prestataires` en table à compléter, indexée par le numéro de ligne Excel."""
    brut = pd.read_excel(chemin, sheet_name="prestataires", dtype=object)
    if "Nom" not in brut.columns:
        raise ValueError("colonne Nom obligatoire")

    brut = brut.reindex(columns=list(LUES)).rename(columns=LUES).dropna(how="all")
    brut.index = brut.index + DECALAGE_LIGNE

    df = pd.DataFrame(
        {
            "nom": _texte(brut["nom"]),
            "type": _en_codes(brut["type"], libelles.TYPES),
            "secteur": pd.NA,
            "pays": pd.NA,
            "region": pd.NA,
            "ville": _texte(brut["ville"]),
            "adresse": pd.NA,
            "latitude": _coordonnee(brut["latitude"]),
            "longitude": _coordonnee(brut["longitude"]),
        },
        index=brut.index,
    )
    saisie = df["latitude"].notna() | df["longitude"].notna()
    df["source_coordonnees"] = pd.Series("excel", index=df.index).where(saisie)
    df["confiance_coordonnees"] = pd.Series(CONFIANCE_EXCEL, index=df.index).where(saisie)
    df["ref_coordonnees"] = None
    df["date_coordonnees"] = None
    df["controle"] = None
    df["ecart_km"] = None
    return ACompleter.validate(df, lazy=True)


def erreurs_lisibles(erreur: pandera.errors.SchemaErrors) -> list[dict]:
    """Une erreur par ligne Excel, colonne et règle, dans l'ordre des lignes."""
    colonnes_excel = {code: entete for entete, code in LUES.items()}
    erreurs = {}
    for cas in erreur.failure_cases.to_dict("records"):
        if pd.isna(cas["index"]):
            continue
        check = str(cas["check"])
        regle = next((texte for prefixe, texte in REGLES if check.startswith(prefixe)), check)
        de_ligne = regle in REGLES_DE_LIGNE
        colonne = None if de_ligne else colonnes_excel.get(cas["column"], cas["column"])
        valeur = None if de_ligne or pd.isna(cas["failure_case"]) else str(cas["failure_case"])
        cle = (int(cas["index"]), colonne, regle)
        erreurs.setdefault(
            cle, {"ligne": cle[0], "colonne": colonne, "valeur": valeur, "regle": regle}
        )
    return sorted(erreurs.values(), key=lambda e: e["ligne"])


def erreur_de_fichier(erreur: ValueError) -> dict:
    """Refus du fichier entier (en-têtes), au format de `erreurs_lisibles`."""
    return {"ligne": None, "colonne": None, "valeur": None, "regle": str(erreur)}
