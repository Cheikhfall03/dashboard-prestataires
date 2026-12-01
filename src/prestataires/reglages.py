"""Réglages de l'application et clés d'API dans `.env` (ADR-0024)."""

import re
from pathlib import Path

from pydantic import BaseModel, Field

LONGUEUR_MAX_CLE = 200
CHIFFRES_VISIBLES = 4


class Reglages(BaseModel):
    osm: bool = True
    google: bool = True
    plafond: int = Field(default=200, ge=0)
    modele_gemini: str | None = None


def ecrire_cle(chemin_env: Path, nom: str, valeur: str) -> None:
    """Remplace ou ajoute `nom=valeur` dans `.env` sans toucher aux autres lignes."""
    if not valeur or len(valeur) > LONGUEUR_MAX_CLE or re.search(r"\s", valeur):
        raise ValueError("clé vide, trop longue ou contenant un espace")
    lignes = chemin_env.read_text().splitlines() if chemin_env.exists() else []
    nouvelle = f"{nom}={valeur}"
    remplacees = [nouvelle if ligne.startswith(f"{nom}=") else ligne for ligne in lignes]
    if nouvelle not in remplacees:
        remplacees.append(nouvelle)
    chemin_env.write_text("\n".join(remplacees) + "\n")


def masquer(valeur: str | None) -> str | None:
    if not valeur:
        return None
    visibles = valeur[-CHIFFRES_VISIBLES:] if len(valeur) > CHIFFRES_VISIBLES else ""
    return "••••" + visibles


def lire_reglages(chemin: Path) -> Reglages:
    return Reglages.model_validate_json(chemin.read_text()) if chemin.exists() else Reglages()


def ecrire_reglages(chemin: Path, reglages: Reglages) -> None:
    chemin.write_text(reglages.model_dump_json(indent=2))


def modeles_gemini(cle: str) -> list[str]:
    """Modèles Gemini disponibles avec cette clé qui savent générer du texte."""
    from google import genai

    client = genai.Client(api_key=cle)
    return sorted(
        m.name.removeprefix("models/")
        for m in client.models.list()
        if "generateContent" in (m.supported_actions or []) and "gemini" in m.name
    )
