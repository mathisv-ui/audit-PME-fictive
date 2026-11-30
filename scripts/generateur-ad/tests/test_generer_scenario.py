"""Tests du générateur (bibliothèque standard : python -m unittest discover tests)."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE))

import generer_scenario as g  # noqa: E402


def charger():
    config = json.loads((RACINE / "config" / "scenario_corvelle.json").read_text(encoding="utf-8"))
    prenoms = g.charger_liste(RACINE / "data" / "prenoms.txt")
    noms = g.charger_liste(RACINE / "data" / "noms.txt")
    return config, prenoms, noms


class TestOutils(unittest.TestCase):
    def test_normaliser_retire_accents_et_espaces(self):
        self.assertEqual(g.normaliser("Hélène"), "helene")
        self.assertEqual(g.normaliser("Le Gall"), "legall")
        self.assertEqual(g.normaliser("Jean-Marc"), "jean-marc")

    def test_login_unique_et_court(self):
        pris = set()
        premier = g.construire_login("Anne-Laure", "Da Silva", pris)
        second = g.construire_login("Anne-Laure", "Da Silva", pris)
        self.assertNotEqual(premier, second)
        long = g.construire_login("Jean-Marc", "Chevalier-Fontaine", pris)
        self.assertLessEqual(len(long), g.LONGUEUR_MAX_LOGIN)
        self.assertFalse(long.endswith((".", "-")))


class TestScenario(unittest.TestCase):
    def setUp(self):
        self.config, self.prenoms, self.noms = charger()
        self.scenario, self.corrige = g.generer(self.config, self.prenoms, self.noms, 2026)

    def test_reproductible(self):
        autre, _ = g.generer(self.config, self.prenoms, self.noms, 2026)
        self.assertEqual(self.scenario, autre)

    def test_effectif_des_salaries(self):
        attendu = sum(s["effectif"] for s in self.config["services"])
        salaries = [u for u in self.scenario["utilisateurs"] if u["type"] == "salarie"]
        self.assertEqual(len(salaries), attendu)

    def test_logins_et_noms_uniques(self):
        logins = [u["login"] for u in self.scenario["utilisateurs"]]
        self.assertEqual(len(logins), len(set(logins)))
        noms = [u["nom_affiche"] for u in self.scenario["utilisateurs"]]
        self.assertEqual(len(noms), len(set(noms)))
        self.assertTrue(all(len(l) <= g.LONGUEUR_MAX_LOGIN for l in logins))

    def test_chaque_faiblesse_du_catalogue_est_plantee(self):
        codes = {ligne["code"] for ligne in self.corrige}
        self.assertTrue(set(g.CATALOGUE) <= codes)

    def test_corrige_coherent_avec_les_objets(self):
        objets = {u["login"]: u for u in self.scenario["utilisateurs"]}
        objets.update({gr["nom"]: gr for gr in self.scenario["groupes"]})
        for ligne in self.corrige:
            if ligne["origine"] == "script":
                self.assertIn(ligne["code"], objets[ligne["objet"]]["faiblesses"])

    def test_parents_des_ou_declares_avant(self):
        vus = set()
        for chemin in self.scenario["ous"]:
            if len(chemin) > 1:
                self.assertIn(tuple(chemin[:-1]), vus)
            vus.add(tuple(chemin))
        for objet in self.scenario["utilisateurs"] + self.scenario["groupes"]:
            if objet["ou"] is not None:
                self.assertIn(tuple(objet["ou"]), vus)

    def test_groupes_references_existent(self):
        noms_groupes = {gr["nom"] for gr in self.scenario["groupes"]}
        for u in self.scenario["utilisateurs"]:
            self.assertTrue(set(u["groupes"]) <= noms_groupes)
            self.assertTrue(set(u["groupes_privilegies"]) <= g.GROUPES_PRIVILEGIES)

    def test_aucun_mot_de_passe_dans_le_scenario(self):
        texte = json.dumps(self.scenario, ensure_ascii=False)
        self.assertNotIn("Hiver", texte)
        self.assertNotIn("Azerty", texte)
        for u in self.scenario["utilisateurs"]:
            if "mot de passe" in u["description"] or "mdp" in u["description"]:
                self.assertIn("{MDP}", u["description"])

    def test_refuse_un_domaine_hors_internal(self):
        config = dict(self.config, domaine_dns="entreprise.fr")
        with self.assertRaises(ValueError):
            g.generer(config, self.prenoms, self.noms, 1)

    def test_ecriture_des_fichiers(self):
        with tempfile.TemporaryDirectory() as dossier:
            chemin_json, chemin_csv = g.ecrire_sorties(self.scenario, self.corrige, Path(dossier))
            relu = json.loads(chemin_json.read_text(encoding="utf-8"))
            self.assertEqual(relu, self.scenario)
            entete = chemin_csv.read_text(encoding="utf-8-sig").splitlines()[0]
            self.assertTrue(entete.startswith("code;intitule;objet"))


if __name__ == "__main__":
    unittest.main()
