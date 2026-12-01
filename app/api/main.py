"""API de l'application (ADR-0016, ADR-0019).

Lancement : uv run --env-file .env uvicorn app.api.main:app --reload
"""

import datetime as dt
import io
import json
import os
import uuid
from dataclasses import dataclass
from functools import lru_cache, partial
from pathlib import Path
from typing import Annotated, Literal

import geopandas as gpd
import pandas as pd
import pandera.errors
import requests
import shapely
from fastapi import Depends, FastAPI, HTTPException, UploadFile
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel

from prestataires import libelles
from prestataires.analytique import couverture_resume, qualite, reseau
from prestataires.arbitre import COLONNES, SEUIL_SUR, Modele, arbitrer, modele_gemini, sures
from prestataires.couverture import BORNES_HABITANTS, bornes_quintiles, couverture, regions
from prestataires.excel import (
    creer_modele,
    ecrire_excel,
    erreur_de_fichier,
    erreurs_lisibles,
    lire_excel,
)
from prestataires.geocodage import (
    PLAFOND_GOOGLE,
    Geocodage,
    cartographier,
    decider,
    geocoder,
    recherche_google,
)
from prestataires.google import Api, PlafondDepasse, api_google
from prestataires.reglages import (
    Reglages,
    ecrire_cle,
    ecrire_reglages,
    lire_reglages,
    masquer,
    modeles_gemini,
)
from prestataires.verification import CONSIGNE as CONSIGNE_POSITIONS
from prestataires.verification import (
    AvisPosition,
    accepter,
    arbitrer_positions,
    candidats_google,
    candidats_osm,
    rapport,
    statuer,
)

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
INTERIM = Path("data/interim")
# Tolérance de simplification des limites envoyées à la carte, en degrés (environ 1 km).
SIMPLIFICATION = 0.01
MODELE_GEMINI = "gemini-3.8-flash"
CHEMIN_ENV = Path(".env")
CHEMIN_REGLAGES = INTERIM / "reglages.json"
VARIABLES_CLES = {"google": "GOOGLE_MAPS_API_KEY", "gemini": "GEMINI_API_KEY"}


@dataclass
class References:
    osm: pd.DataFrame
    limites: gpd.GeoDataFrame
    localites: pd.DataFrame
    google: Api | None
    cache_google: Path
    gemini: Modele | None
    cache_gemini: Path
    gemini_positions: Modele | None
    cache_verification_google: Path
    cache_verification_gemini: Path


def _modele_choisi() -> str:
    choisi = lire_reglages(CHEMIN_REGLAGES).modele_gemini
    return choisi or os.environ.get("GEMINI_MODELE", MODELE_GEMINI)


@lru_cache
def references() -> References:
    cle = os.environ.get("GOOGLE_MAPS_API_KEY")
    cle_gemini = os.environ.get("GEMINI_API_KEY")
    return References(
        pd.read_parquet(INTERIM / "osm_sante.parquet"),
        gpd.read_parquet(INTERIM / "departements.parquet"),
        pd.read_parquet(INTERIM / "osm_localites.parquet"),
        api_google(cle) if cle else None,
        INTERIM / "google_cache.json",
        modele_gemini(cle_gemini, _modele_choisi()) if cle_gemini else None,
        INTERIM / "gemini_arbitre.json",
        modele_gemini(cle_gemini, _modele_choisi(), CONSIGNE_POSITIONS, AvisPosition)
        if cle_gemini
        else None,
        INTERIM / "verification_google.json",
        INTERIM / "verification_gemini.json",
    )


Refs = Annotated[References, Depends(references)]


@dataclass
class Fichiers:
    env: Path
    reglages: Path


def fichiers() -> Fichiers:
    return Fichiers(CHEMIN_ENV, CHEMIN_REGLAGES)


Fic = Annotated[Fichiers, Depends(fichiers)]
app = FastAPI(title="Prestataires")
MESSAGES_GOOGLE = {
    401: "Google Places refuse la clé (401) : vérifiez la clé, que Places API (New) est activée "
    "sur le projet Google Cloud et que la facturation est active.",
    403: "Google Places refuse l'accès (403) : vérifiez les restrictions de la clé et que "
    "Places API (New) est activée.",
    429: "Quota Google Places dépassé (429) : réessayez plus tard ou relevez le quota.",
}


def message_google(erreur: requests.HTTPError) -> str:
    code = erreur.response.status_code if erreur.response is not None else None
    return MESSAGES_GOOGLE.get(code, f"Google Places a répondu par une erreur ({code}).")


@app.exception_handler(requests.HTTPError)
def refus_google(_requete, erreur: requests.HTTPError) -> JSONResponse:
    return JSONResponse({"detail": message_google(erreur)}, status_code=502)


cartographies: dict[str, Geocodage] = {}
geocodages: dict[str, Geocodage] = {}
suggestions: dict[str, pd.DataFrame] = {}
# Activité IA par géocodage, et géocodage d'origine de chaque cartographie.
journaux: dict[str, dict[str, int]] = {}
verifications: dict[str, pd.DataFrame] = {}
origines: dict[str, str] = {}


class Choix(BaseModel):
    ligne: int


class Cle(BaseModel):
    valeur: str


class Decision(BaseModel):
    ligne: int
    confirme: bool


def _enregistrements(df: pd.DataFrame) -> list[dict]:
    return json.loads(df.reset_index(names="ligne").to_json(orient="records"))


def _etat(identifiant: str, resultat: Geocodage) -> dict:
    proposees = (
        suggestions.get(identifiant, pd.DataFrame(columns=COLONNES))
        .reindex(resultat.a_verifier.index)
        .dropna(subset=["decision"])
    )
    return {
        "id": identifiant,
        "prestataires": _enregistrements(resultat.prestataires),
        "a_verifier": _enregistrements(resultat.a_verifier),
        "incomplets": _enregistrements(resultat.incomplets),
        "non_trouves": _enregistrements(resultat.non_trouves),
        "hors_zone": _enregistrements(resultat.hors_zone),
        "suggestions": _enregistrements(proposees),
        "suggestions_sures": len(sures(proposees, SEUIL_SUR)),
    }


def _enregistrer(sessions: dict[str, Geocodage], resultat: Geocodage) -> dict:
    identifiant = uuid.uuid4().hex
    sessions[identifiant] = resultat
    return _etat(identifiant, resultat)


def _session(sessions: dict[str, Geocodage], identifiant: str) -> Geocodage:
    if identifiant not in sessions:
        raise HTTPException(404, "session inconnue")
    return sessions[identifiant]


async def _lire(fichier: UploadFile) -> pd.DataFrame | JSONResponse:
    try:
        return lire_excel(io.BytesIO(await fichier.read()))
    except pandera.errors.SchemaErrors as erreur:
        return JSONResponse({"erreurs": erreurs_lisibles(erreur)}, status_code=422)
    except ValueError as erreur:
        return JSONResponse({"erreurs": [erreur_de_fichier(erreur)]}, status_code=422)


def _xlsx(ecrire, nom: str) -> Response:
    tampon = io.BytesIO()
    ecrire(tampon)
    entete = {"Content-Disposition": f'attachment; filename="{nom}"'}
    return Response(tampon.getvalue(), media_type=XLSX, headers=entete)


def _geojson(zones: gpd.GeoDataFrame) -> dict:
    zones = zones.copy()
    zones["geometry"] = shapely.coverage_simplify(zones.geometry.to_numpy(), SIMPLIFICATION)
    return json.loads(zones.to_json())


@app.get("/api/modele")
def modele() -> Response:
    return _xlsx(creer_modele, "modele_prestataires.xlsx")


@app.get("/api/configuration")
def configuration(refs: Refs) -> dict:
    return {"google": refs.google is not None, "gemini": refs.gemini is not None}


@app.post("/api/cartographies")
async def nouvelle_cartographie(fichier: UploadFile, refs: Refs):
    lu = await _lire(fichier)
    if isinstance(lu, JSONResponse):
        return lu
    return _enregistrer(cartographies, cartographier(lu, refs.limites, refs.localites))


@app.get("/api/cartographies/{identifiant}")
def etat_cartographie(identifiant: str) -> dict:
    return _etat(identifiant, _session(cartographies, identifiant))


@app.get("/api/cartographies/{identifiant}/couverture")
def couverture_cartographie(
    identifiant: str,
    refs: Refs,
    type: str | None = None,
    niveau: Literal["region", "departement"] = "departement",
) -> dict:
    limites = regions(refs.limites) if niveau == "region" else refs.limites
    zones = couverture(_session(cartographies, identifiant).prestataires, limites, type)
    return _geojson(zones.assign(population=zones["population"].round())) | {
        "bornes": bornes_quintiles(zones["habitants_par_prestataire"])
    }


@app.post("/api/geocodages")
async def nouveau_geocodage(
    fichier: UploadFile,
    refs: Refs,
    plafond: int = PLAFOND_GOOGLE,
    osm: bool = True,
    google: bool = True,
):
    lu = await _lire(fichier)
    if isinstance(lu, JSONResponse):
        return lu
    aujourdhui = dt.date.today()
    reference = refs.osm if osm else None
    api = refs.google if google else None
    recherche = recherche_google(api, refs.cache_google, plafond, aujourdhui)
    try:
        resultat = geocoder(lu, reference, refs.limites, refs.localites, recherche, aujourdhui)
    except PlafondDepasse as erreur:
        return JSONResponse({"appels": erreur.appels, "plafond": plafond}, status_code=409)
    etat = _enregistrer(geocodages, resultat)
    journaux[etat["id"]] = {
        "lignes_google": len(lu) if api else 0,
        "a_verifier_initial": len(resultat.a_verifier),
        "decisions_manuelles": 0,
        "suggestions_demandees": 0,
        "suggestions_appliquees": 0,
    }
    return etat


@app.get("/api/geocodages/{identifiant}")
def etat_geocodage(identifiant: str) -> dict:
    return _etat(identifiant, _session(geocodages, identifiant))


@app.post("/api/geocodages/{identifiant}/decisions")
def decision(identifiant: str, choix: Decision, refs: Refs) -> dict:
    resultat = _session(geocodages, identifiant)
    if choix.ligne not in resultat.a_verifier.index:
        raise HTTPException(404, "ligne absente de la liste à vérifier")
    geocodages[identifiant] = decider(
        resultat, choix.ligne, choix.confirme, refs.limites, refs.localites
    )
    journaux[identifiant]["decisions_manuelles"] += 1
    return _etat(identifiant, geocodages[identifiant])


@app.post("/api/geocodages/{identifiant}/arbitrage")
def arbitrage(identifiant: str, refs: Refs) -> dict:
    resultat = _session(geocodages, identifiant)
    if refs.gemini is None:
        raise HTTPException(503, "Gemini non configuré")
    suggestions[identifiant] = arbitrer(resultat, refs.gemini, refs.cache_gemini)
    journaux[identifiant]["suggestions_demandees"] += len(suggestions[identifiant])
    return _etat(identifiant, resultat)


@app.post("/api/geocodages/{identifiant}/arbitrage/appliquer")
def appliquer_arbitrage(identifiant: str, refs: Refs, seuil: float = SEUIL_SUR) -> dict:
    resultat = _session(geocodages, identifiant)
    if identifiant not in suggestions:
        raise HTTPException(409, "aucun arbitrage pour ce géocodage")
    a_trancher = suggestions[identifiant].reindex(resultat.a_verifier.index).dropna()
    appliquees = sures(a_trancher, seuil)
    for ligne, confirme in appliquees:
        resultat = decider(resultat, ligne, confirme, refs.limites, refs.localites)
    geocodages[identifiant] = resultat
    journaux[identifiant]["suggestions_appliquees"] += len(appliquees)
    return _etat(identifiant, resultat)


@app.get("/api/geocodages/{identifiant}/export")
def exporter(identifiant: str) -> Response:
    resultat = _session(geocodages, identifiant)
    return _xlsx(
        partial(ecrire_excel, prestataires=resultat.lignes_completees),
        "prestataires_geocodes.xlsx",
    )


@app.post("/api/geocodages/{identifiant}/cartographie")
def vers_cartographie(identifiant: str, refs: Refs) -> dict:
    lignes = _session(geocodages, identifiant).lignes
    etat = _enregistrer(cartographies, cartographier(lignes, refs.limites, refs.localites))
    origines[etat["id"]] = identifiant
    return etat


@app.get("/api/cartographies/{identifiant}/analytique")
def analytique(identifiant: str, refs: Refs, type: str | None = None) -> dict:
    resultat = _session(cartographies, identifiant)
    prestataires = resultat.prestataires
    zones = couverture(prestataires, refs.limites, type)
    origine = origines.get(identifiant)
    ia = None
    if origine:
        ia = journaux[origine] | {"a_verifier_restant": len(geocodages[origine].a_verifier)}
    return {
        "reseau": reseau(prestataires),
        "couverture": couverture_resume(zones, BORNES_HABITANTS),
        "qualite": qualite(resultat.lignes),
        "ia": ia,
    }


@app.get("/api/departements")
def carte_departements(refs: Refs) -> dict:
    return _geojson(
        refs.limites[["pays", "code", "district", "region", "departement", "niveau", "geometry"]]
    )


@app.get("/api/libelles")
def textes() -> dict:
    return {
        "types": libelles.TYPES,
        "pays": libelles.PAYS,
        "sources": libelles.SOURCES,
        "controles": libelles.CONTROLES,
        "verifications": libelles.VERIFICATIONS,
        "niveaux": libelles.NIVEAUX,
        "bornes_habitants": BORNES_HABITANTS,
    }


def _reglages(fic: Fichiers) -> dict:
    return {
        "cles": {service: masquer(os.environ.get(var)) for service, var in VARIABLES_CLES.items()},
        "reglages": lire_reglages(fic.reglages).model_dump(),
    }


def _variable(service: str) -> str:
    if service not in VARIABLES_CLES:
        raise HTTPException(404, "service inconnu")
    return VARIABLES_CLES[service]


@app.get("/api/reglages")
def lire_les_reglages(fic: Fic) -> dict:
    return _reglages(fic)


@app.put("/api/reglages")
def enregistrer_reglages(reglages: Reglages, fic: Fic) -> dict:
    ecrire_reglages(fic.reglages, reglages)
    references.cache_clear()
    return _reglages(fic)


@app.put("/api/reglages/cles/{service}")
def enregistrer_cle(service: str, cle: Cle, fic: Fic) -> dict:
    variable = _variable(service)
    try:
        ecrire_cle(fic.env, variable, cle.valeur)
    except ValueError as erreur:
        raise HTTPException(422, str(erreur)) from erreur
    os.environ[variable] = cle.valeur
    references.cache_clear()
    return _reglages(fic)


@app.post("/api/reglages/cles/{service}/test")
def tester_cle(service: str) -> dict:
    valeur = os.environ.get(_variable(service))
    if not valeur:
        return {"ok": False, "message": "clé absente"}
    try:
        if service == "gemini":
            return {"ok": True, "message": f"{len(modeles_gemini(valeur))} modèles disponibles"}
        api_google(valeur)("pharmacie, Dakar, Sénégal", "SN")
        return {"ok": True, "message": "Google Places répond"}
    except requests.HTTPError as erreur:
        return {"ok": False, "message": message_google(erreur)}
    except Exception as erreur:  # le message du service est affiché tel quel dans Réglages
        return {"ok": False, "message": str(erreur)[:300]}


@app.get("/api/reglages/modeles")
def lister_modeles() -> list[str]:
    valeur = os.environ.get(VARIABLES_CLES["gemini"])
    if not valeur:
        raise HTTPException(409, "clé Gemini absente")
    return modeles_gemini(valeur)


def _etat_verification(identifiant: str) -> dict:
    statuts = verifications[identifiant]
    lignes = _session(cartographies, identifiant).lignes
    return {
        "id": identifiant,
        "lignes": _enregistrements(rapport(lignes, statuts)),
        "comptes": {k: int(v) for k, v in statuts["statut"].value_counts().items()},
    }


@app.post("/api/cartographies/{identifiant}/verification")
def verifier(
    identifiant: str,
    refs: Refs,
    osm: bool = True,
    google: bool = True,
    gemini: bool = True,
    plafond: int = PLAFOND_GOOGLE,
):
    lignes = _session(cartographies, identifiant).lignes
    morceaux = [candidats_osm(lignes, refs.osm)] if osm else []
    if google and refs.google is not None:
        try:
            morceaux.append(
                candidats_google(
                    lignes, refs.google, refs.cache_verification_google, plafond, dt.date.today()
                )
            )
        except PlafondDepasse as erreur:
            return JSONResponse({"appels": erreur.appels, "plafond": plafond}, status_code=409)
    candidats = pd.concat(morceaux) if morceaux else candidats_osm(lignes.iloc[0:0], refs.osm)
    statuts = statuer(lignes, candidats)
    if gemini and refs.gemini_positions is not None:
        statuts = arbitrer_positions(
            lignes, statuts, candidats, refs.gemini_positions, refs.cache_verification_gemini
        )
    verifications[identifiant] = statuts
    return _etat_verification(identifiant)


def _verification(identifiant: str) -> pd.DataFrame:
    _session(cartographies, identifiant)
    if identifiant not in verifications:
        raise HTTPException(409, "aucune vérification pour cette cartographie")
    return verifications[identifiant]


@app.get("/api/cartographies/{identifiant}/verification")
def etat_verification(identifiant: str) -> dict:
    _verification(identifiant)
    return _etat_verification(identifiant)


def _accepter(identifiant: str, lignes_acceptees: list[int], refs: References) -> dict:
    resultat = cartographies[identifiant]
    lignes, statuts = resultat.lignes, verifications[identifiant]
    for ligne in lignes_acceptees:
        lignes, statuts = accepter(lignes, statuts, ligne)
    cartographies[identifiant] = cartographier(lignes, refs.limites, refs.localites)
    verifications[identifiant] = statuts
    return _etat_verification(identifiant)


@app.post("/api/cartographies/{identifiant}/verification/accepter")
def accepter_position(identifiant: str, choix: Choix, refs: Refs) -> dict:
    statuts = _verification(identifiant)
    if choix.ligne not in statuts.index or pd.isna(statuts.loc[choix.ligne, "latitude"]):
        raise HTTPException(404, "aucune position proposée pour cette ligne")
    return _accepter(identifiant, [choix.ligne], refs)


@app.post("/api/cartographies/{identifiant}/verification/accepter-decalees")
def accepter_decalees(identifiant: str, refs: Refs) -> dict:
    statuts = _verification(identifiant)
    return _accepter(identifiant, statuts.index[statuts["statut"] == "decalee"].tolist(), refs)


@app.get("/api/cartographies/{identifiant}/verification/export")
def exporter_verification(identifiant: str) -> Response:
    statuts = _verification(identifiant)
    lignes = cartographies[identifiant].lignes_completees
    colonnes = pd.DataFrame(
        {
            "Vérification": statuts["statut"].map(libelles.VERIFICATIONS),
            "Écart (km)": statuts["distance_km"].round(2),
            "Preuve": statuts["nom_trouve"],
        }
    ).reindex(lignes.index)
    return _xlsx(
        partial(ecrire_excel, prestataires=lignes, supplementaires=colonnes),
        "prestataires_verifies.xlsx",
    )
