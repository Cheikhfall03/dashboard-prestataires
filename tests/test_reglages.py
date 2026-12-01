import pytest

from prestataires.reglages import Reglages, ecrire_cle, ecrire_reglages, lire_reglages, masquer


def test_cle_ajoutee_a_un_env_existant(tmp_path):
    env = tmp_path / ".env"
    env.write_text("MYSQL_PORT=3307\n")
    ecrire_cle(env, "GEMINI_API_KEY", "abc123")
    assert env.read_text() == "MYSQL_PORT=3307\nGEMINI_API_KEY=abc123\n"


def test_cle_remplacee_sans_toucher_aux_autres_lignes(tmp_path):
    env = tmp_path / ".env"
    env.write_text("A=1\nGEMINI_API_KEY=ancienne\nB=2\n")
    ecrire_cle(env, "GEMINI_API_KEY", "nouvelle")
    assert env.read_text() == "A=1\nGEMINI_API_KEY=nouvelle\nB=2\n"


def test_env_absent_cree(tmp_path):
    env = tmp_path / ".env"
    ecrire_cle(env, "GOOGLE_MAPS_API_KEY", "xyz")
    assert env.read_text() == "GOOGLE_MAPS_API_KEY=xyz\n"


@pytest.mark.parametrize("valeur", ["", "a b", "a\nB=2", "x" * 300])
def test_valeur_refusee(tmp_path, valeur):
    with pytest.raises(ValueError):
        ecrire_cle(tmp_path / ".env", "GEMINI_API_KEY", valeur)


@pytest.mark.parametrize(
    ("valeur", "attendu"), [("abcdef1a2b", "••••1a2b"), ("abc", "••••"), (None, None), ("", None)]
)
def test_masquer(valeur, attendu):
    assert masquer(valeur) == attendu


def test_reglages_par_defaut_si_fichier_absent(tmp_path):
    assert lire_reglages(tmp_path / "reglages.json") == Reglages()


def test_reglages_relus(tmp_path):
    chemin = tmp_path / "reglages.json"
    reglages = Reglages(osm=True, google=False, plafond=50, modele_gemini="gemini-x")
    ecrire_reglages(chemin, reglages)
    assert lire_reglages(chemin) == reglages
