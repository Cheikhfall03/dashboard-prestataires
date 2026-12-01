"""Libellés affichés pour les codes du format standard (ADR-0005)."""

TYPES = {
    "pharmacie": "Pharmacie",
    "clinique": "Clinique",
    "hopital": "Hôpital",
    "cabinet_medical": "Cabinet médical",
    "cabinet_dentaire": "Cabinet dentaire",
    "laboratoire": "Laboratoire",
    "gynecologie": "Gynécologie",
    "opticien": "Opticien",
    "pediatrie": "Pédiatrie",
    "radiologie": "Radiologie",
    "centre_sante": "Centre de santé",
    "autre": "Autre",
}
PAYS = {"SN": "Sénégal", "CI": "Côte d'Ivoire"}
SOURCES = {
    "base": "Base",
    "excel": "Fichier",
    "osm": "OSM",
    "google": "Google",
    "centre_ville": "Centre de la ville",
}
CONTROLES = {
    "concordant": "OSM et Google concordent",
    "proche": "OSM et Google proches",
    "divergent": "OSM et Google divergent",
    "osm": "OSM seul",
    "google": "Google seul",
    "ecart_fichier": "Écart avec Google",
}
VERIFICATIONS = {
    "verifiee": "Vérifiée",
    "decalee": "Décalée",
    "douteuse": "Douteuse",
    "non_confirmee": "Non confirmée",
    "corrigee": "Corrigée",
}
NIVEAUX = {
    "region": "Région",
    "departement": "Département",
    "commune": "Commune",
    "sous_prefecture": "Sous-préfecture",
}
