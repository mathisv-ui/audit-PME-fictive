#!/usr/bin/env python3
"""
generer_scenario.py - Générateur d'annuaire Active Directory fictif pour un lab d'audit.

Lit une configuration JSON (entreprise, services, faiblesses voulues) et produit :
  - scenario.json          : OU, groupes et utilisateurs à créer, avec leurs faiblesses ;
  - corrige_faiblesses.csv : la liste des faiblesses plantées (le « corrigé » de l'audit).

Aucun mot de passe n'est produit ici. Les mots de passe sont générés au moment de
l'import, sur le contrôleur de domaine du lab, par powershell/Appliquer-Scenario.ps1.

Bibliothèque standard uniquement (Python 3.10 ou plus).
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import sys
import unicodedata
from datetime import date, timedelta
from pathlib import Path

VERSION = "0.1.0"
LONGUEUR_MAX_LOGIN = 20  # limite historique du sAMAccountName
RACINE = Path(__file__).resolve().parent

# Groupes à privilèges que le script PowerShell sait résoudre (par SID, donc
# indépendamment de la langue de Windows Server).
GROUPES_PRIVILEGIES = {"ADMINS_DU_DOMAINE", "OPERATEURS_DE_COMPTE", "OPERATEURS_DE_SAUVEGARDE"}

# Catalogue des faiblesses plantées par le script.
# La gravité est indicative : c'est l'audit de la phase 2 qui la confirmera.
CATALOGUE = {
    "F01": ("Compte nominatif du quotidien membre de « Admins du domaine »", "Élevée"),
    "F02": ("Mot de passe qui n'expire jamais", "Moyenne"),
    "F03": ("Compte de service membre de « Admins du domaine »", "Élevée"),
    "F04": ("Compte de service avec SPN et mot de passe faible (exposé au Kerberoasting)", "Élevée"),
    "F05": ("Pré-authentification Kerberos désactivée (exposé à l'AS-REP roasting)", "Élevée"),
    "F06": ("Mot de passe non requis (indicateur PASSWD_NOTREQD)", "Moyenne"),
    "F07": ("Mot de passe en clair dans l'attribut description", "Élevée"),
    "F08": ("Ancien salarié dont le compte est toujours actif", "Moyenne"),
    "F09": ("Compte générique partagé entre plusieurs personnes", "Moyenne"),
    "F10": ("Compte laissé dans le conteneur par défaut « Users » (hors OU, hors GPO ciblées)", "Faible"),
    "F11": ("Groupe de support membre de « Opérateurs de compte »", "Élevée"),
    "F12": ("Prestataire externe resté membre de « Admins du domaine »", "Élevée"),
    "F13": ("Mot de passe faible construit sur un motif prévisible", "Élevée"),
}

# Faiblesses présentes par défaut : le script ne les crée pas, il les documente
# pour que le corrigé soit complet. À vérifier dans la VM avant de les reporter.
PAR_DEFAUT = [
    ("D01", "Politique de mot de passe par défaut : 7 caractères minimum, aucun verrouillage de compte",
     "Default Domain Policy", "Élevée"),
    ("D02", "Tout utilisateur authentifié peut joindre jusqu'à 10 machines au domaine (ms-DS-MachineAccountQuota)",
     "Domaine", "Moyenne"),
    ("D03", "Pas de LAPS : mot de passe administrateur local identique et jamais changé",
     "Postes et serveurs", "Élevée"),
    ("D04", "Compte « Administrateur » intégré utilisé pour l'administration courante",
     "Administrateur", "Moyenne"),
    ("D05", "Réseau plat : postes, serveurs et contrôleur de domaine dans le même sous-réseau",
     "10.10.10.0/24", "Moyenne"),
    ("D06", "Postes laissés dans le conteneur par défaut « Computers »",
     "PC-001", "Faible"),
]


# --------------------------------------------------------------------------- outils

def charger_liste(chemin: Path) -> list[str]:
    """Lit un fichier texte : une valeur par ligne, lignes vides et commentaires ignorés."""
    lignes = chemin.read_text(encoding="utf-8").splitlines()
    return [l.strip() for l in lignes if l.strip() and not l.lstrip().startswith("#")]


def normaliser(texte: str) -> str:
    """'Le Gall' -> 'legall', 'Jean-Marc' -> 'jean-marc' : minuscules, sans accents ni espaces."""
    sans_accents = unicodedata.normalize("NFKD", texte).encode("ascii", "ignore").decode("ascii")
    return "".join(c for c in sans_accents.lower() if c.isalnum() or c == "-")


def construire_login(prenom: str, nom: str, deja_pris: set[str]) -> str:
    """Login 'prenom.nom', 20 caractères maximum, suffixe numérique en cas de doublon."""
    base = f"{normaliser(prenom)}.{normaliser(nom)}"[:LONGUEUR_MAX_LOGIN].rstrip(".-")
    login, n = base, 2
    while login in deja_pris:
        suffixe = str(n)
        login = base[: LONGUEUR_MAX_LOGIN - len(suffixe)].rstrip(".-") + suffixe
        n += 1
    deja_pris.add(login)
    return login


def nouvel_utilisateur(login: str, type_compte: str, ou: list[str] | None, **champs) -> dict:
    """Crée la fiche d'un compte avec toutes les clés attendues par le script PowerShell.

    ou = None signifie « conteneur par défaut Users » (faiblesse F10).
    """
    fiche = {
        "login": login,
        "type": type_compte,
        "ou": ou,
        "prenom": "",
        "nom": "",
        "nom_affiche": login,
        "service": "",
        "fonction": "",
        "description": "",
        "mdp_classe": "fort",
        "mdp_n_expire_jamais": False,
        "mdp_non_requis": False,
        "mdp_non_modifiable": False,
        "sans_preauth_kerberos": False,
        "spn": [],
        "groupes": [],
        "groupes_privilegies": [],
        "faiblesses": [],
    }
    inconnus = set(champs) - set(fiche)
    if inconnus:
        raise ValueError(f"Champs inconnus pour {login} : {sorted(inconnus)}")
    fiche.update(champs)
    return fiche


def verifier_config(config: dict) -> None:
    """Contrôles simples, avec des messages clairs plutôt qu'une trace Python."""
    for cle in ("entreprise", "domaine_dns", "services", "faiblesses"):
        if cle not in config:
            raise ValueError(f"Clé obligatoire absente de la configuration : {cle}")
    if not config["domaine_dns"].endswith(".internal"):
        raise ValueError("Par sécurité, le domaine du lab doit se terminer par .internal")
    f = config["faiblesses"]
    for cle in ("F02_taux_mdp_sans_expiration", "F13_taux_mdp_faibles"):
        if not 0 <= f.get(cle, 0) <= 1:
            raise ValueError(f"{cle} doit être compris entre 0 et 1")
    for s in config["services"]:
        if s["effectif"] < 1:
            raise ValueError(f"Effectif invalide pour le service {s['ou']}")
    for compte in config.get("comptes_service", []):
        inconnus = set(compte.get("groupes_privilegies", [])) - GROUPES_PRIVILEGIES
        if inconnus:
            raise ValueError(f"Groupe à privilèges inconnu pour {compte['login']} : {sorted(inconnus)}")


# --------------------------------------------------------------------------- génération

def generer(config: dict, prenoms: list[str], noms: list[str], graine: int) -> tuple[dict, list[dict]]:
    """Construit le scénario et le corrigé. Même graine = même résultat."""
    verifier_config(config)
    alea = random.Random(graine)
    entreprise = config["entreprise"]
    domaine = config["domaine_dns"]
    f = config["faiblesses"]

    racine = [entreprise]
    ou_utilisateurs = racine + ["Utilisateurs"]
    ou_groupes = racine + ["Groupes"]
    ous = [
        racine,
        ou_utilisateurs,
        ou_groupes,
        racine + ["Comptes de service"],
        racine + ["Prestataires"],
        racine + ["Departs"],
        racine + ["Postes"],
        racine + ["Serveurs"],
        ou_utilisateurs + ["Partages"],
    ]
    groupes: list[dict] = []
    utilisateurs: list[dict] = []
    corrige: list[dict] = []
    logins: set[str] = set()
    noms_affiches: set[str] = set()

    def planter(objet: dict, code: str, type_objet: str = "utilisateur") -> None:
        """Note une faiblesse sur l'objet et l'ajoute au corrigé."""
        if code not in objet.setdefault("faiblesses", []):
            objet["faiblesses"].append(code)
        intitule, gravite = CATALOGUE[code]
        nom_objet = objet.get("login") or objet.get("nom")
        corrige.append({"code": code, "intitule": intitule, "objet": nom_objet,
                        "type_objet": type_objet, "origine": "script", "gravite_indicative": gravite})

    def tirer_identite() -> tuple[str, str, str]:
        for _ in range(10_000):
            prenom, nom = alea.choice(prenoms), alea.choice(noms)
            affiche = f"{prenom} {nom}"
            if affiche not in noms_affiches:
                noms_affiches.add(affiche)
                return prenom, nom, affiche
        raise RuntimeError("Pas assez de prénoms et de noms pour des identités uniques")

    # 1. Salariés, service par service ------------------------------------------
    par_service: dict[str, list[dict]] = {}
    for service in config["services"]:
        ou_service = ou_utilisateurs + [service["ou"]]
        ous.append(ou_service)
        groupe = f"GG_{service['ou']}"
        groupes.append({"nom": groupe, "ou": ou_groupes,
                        "description": f"Salariés du service {service['libelle']}",
                        "groupes_privilegies": [], "faiblesses": []})
        par_service[service["ou"]] = []
        for i in range(service["effectif"]):
            prenom, nom, affiche = tirer_identite()
            fonction = service["responsable"] if i == 0 else alea.choice(service["fonctions"])
            u = nouvel_utilisateur(construire_login(prenom, nom, logins), "salarie", ou_service,
                                   prenom=prenom, nom=nom, nom_affiche=affiche,
                                   service=service["libelle"], fonction=fonction, groupes=[groupe])
            utilisateurs.append(u)
            par_service[service["ou"]].append(u)

    salaries = list(utilisateurs)

    def tirer(population: list[dict], nombre: int) -> list[dict]:
        return alea.sample(population, min(nombre, len(population)))

    # 2. Faiblesses sur les salariés ---------------------------------------------
    # F01 : informaticiens et dirigeants admins du domaine avec leur compte du quotidien
    admins = [u for s in f.get("F01_admins_domaine_services_entiers", []) for u in par_service.get(s, [])]
    admins += [par_service[s][0] for s in f.get("F01_admins_domaine_responsables", []) if par_service.get(s)]
    for u in admins:
        u["groupes_privilegies"].append("ADMINS_DU_DOMAINE")
        planter(u, "F01")

    for u in tirer(salaries, round(f.get("F02_taux_mdp_sans_expiration", 0) * len(salaries))):
        u["mdp_n_expire_jamais"] = True
        planter(u, "F02")

    for u in tirer(salaries, round(f.get("F13_taux_mdp_faibles", 0) * len(salaries))):
        u["mdp_classe"] = "faible"
        planter(u, "F13")

    for u in tirer(salaries, f.get("F05_nb_sans_preauth_kerberos", 0)):
        u["sans_preauth_kerberos"] = True
        planter(u, "F05")

    for u in tirer(salaries, f.get("F06_nb_mdp_non_requis", 0)):
        u["mdp_non_requis"] = True
        planter(u, "F06")

    for u in tirer(salaries, f.get("F07_nb_mdp_dans_description", 0)):
        u["description"] = "Nouvel arrivant - mot de passe provisoire : {MDP}"
        planter(u, "F07")

    # F10 : comptes créés « à la main » dans Users, hors de l'arborescence
    hors_ou_possibles = [u for u in salaries if u not in admins]
    for u in tirer(hors_ou_possibles, f.get("F10_nb_comptes_hors_ou", 0)):
        u["ou"] = None
        planter(u, "F10")

    # F11 : groupe de support (informatique + assistanat de direction) dans Opérateurs de compte
    if f.get("F11_support_operateurs_de_compte"):
        support = {"nom": "GG_Support_IT", "ou": ou_groupes,
                   "description": "Support informatique : réinitialisation des mots de passe",
                   "groupes_privilegies": ["OPERATEURS_DE_COMPTE"], "faiblesses": []}
        groupes.append(support)
        planter(support, "F11", "groupe")
        membres = list(par_service.get("Informatique", []))
        membres += [u for u in par_service.get("Direction", []) if u["fonction"] == "Assistanat de direction"][:1]
        for u in membres:
            u["groupes"].append("GG_Support_IT")

    # 3. Anciens salariés toujours actifs (F08) -----------------------------------
    debut = date(2024, 1, 1)
    for _ in range(f.get("F08_nb_anciens_salaries_actifs", 0)):
        service = alea.choice(config["services"])
        prenom, nom, affiche = tirer_identite()
        depart = debut + timedelta(days=alea.randrange(730))
        u = nouvel_utilisateur(construire_login(prenom, nom, logins), "ancien_salarie", racine + ["Departs"],
                               prenom=prenom, nom=nom, nom_affiche=affiche, service=service["libelle"],
                               fonction=alea.choice(service["fonctions"]),
                               description=f"Départ le {depart:%d/%m/%Y} - compte à désactiver",
                               groupes=[f"GG_{service['ou']}"])
        utilisateurs.append(u)
        planter(u, "F08")

    # 4. Comptes partagés (F09, F13, F02) -----------------------------------------
    for compte in config.get("comptes_partages", []):
        u = nouvel_utilisateur(compte["login"], "partage", ou_utilisateurs + ["Partages"],
                               description=compte["description"], mdp_classe="faible",
                               mdp_n_expire_jamais=True, mdp_non_modifiable=True)
        logins.add(compte["login"])
        utilisateurs.append(u)
        for code in ("F09", "F13", "F02"):
            planter(u, code)

    # 5. Comptes de service (F03, F04, F07, F13, F02) -----------------------------
    for compte in config.get("comptes_service", []):
        u = nouvel_utilisateur(compte["login"], "service", racine + ["Comptes de service"],
                               description=compte["description"], mdp_classe="faible",
                               mdp_n_expire_jamais=True,
                               spn=[s.replace("{domaine}", domaine) for s in compte.get("spn", [])],
                               groupes_privilegies=list(compte.get("groupes_privilegies", [])))
        logins.add(compte["login"])
        utilisateurs.append(u)
        if "ADMINS_DU_DOMAINE" in u["groupes_privilegies"]:
            planter(u, "F03")
        if u["spn"]:
            planter(u, "F04")
        if "{MDP}" in u["description"]:
            planter(u, "F07")
        for code in ("F13", "F02"):
            planter(u, code)

    # 6. Prestataire resté admin du domaine (F12) ---------------------------------
    presta = config.get("prestataire")
    if presta and f.get("F12_prestataire_admin_domaine"):
        u = nouvel_utilisateur(presta["login"], "prestataire", racine + ["Prestataires"],
                               description=presta["description"], mdp_n_expire_jamais=True,
                               groupes_privilegies=["ADMINS_DU_DOMAINE"])
        logins.add(presta["login"])
        utilisateurs.append(u)
        planter(u, "F12")
        planter(u, "F02")

    # 7. Faiblesses par défaut, documentées seulement -----------------------------
    for code, intitule, objet, gravite in PAR_DEFAUT:
        corrige.append({"code": code, "intitule": intitule, "objet": objet, "type_objet": "configuration",
                        "origine": "configuration par défaut (à vérifier)", "gravite_indicative": gravite})

    scenario = {
        "generateur": f"generer_scenario.py {VERSION}",
        "avertissement": "Données fictives pour un lab isolé. Ce fichier ne contient aucun mot de passe.",
        "graine": graine,
        "entreprise": entreprise,
        "domaine_dns": domaine,
        "ous": ous,
        "groupes": groupes,
        "utilisateurs": utilisateurs,
    }
    return scenario, corrige


# --------------------------------------------------------------------------- écriture

def ecrire_sorties(scenario: dict, corrige: list[dict], dossier: Path) -> tuple[Path, Path]:
    dossier.mkdir(parents=True, exist_ok=True)
    chemin_json = dossier / "scenario.json"
    chemin_csv = dossier / "corrige_faiblesses.csv"
    chemin_json.write_text(json.dumps(scenario, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # utf-8-sig et point-virgule : le fichier s'ouvre proprement dans Excel en français
    with chemin_csv.open("w", newline="", encoding="utf-8-sig") as fichier:
        colonnes = ["code", "intitule", "objet", "type_objet", "origine", "gravite_indicative"]
        writer = csv.DictWriter(fichier, fieldnames=colonnes, delimiter=";")
        writer.writeheader()
        writer.writerows(sorted(corrige, key=lambda ligne: (ligne["code"], ligne["objet"])))
    return chemin_json, chemin_csv


def resume(scenario: dict, corrige: list[dict]) -> str:
    types: dict[str, int] = {}
    for u in scenario["utilisateurs"]:
        types[u["type"]] = types.get(u["type"], 0) + 1
    codes: dict[str, int] = {}
    for ligne in corrige:
        codes[ligne["code"]] = codes.get(ligne["code"], 0) + 1
    lignes = [f"Domaine : {scenario['domaine_dns']}  (graine {scenario['graine']})",
              f"OU : {len(scenario['ous'])}   Groupes : {len(scenario['groupes'])}   "
              f"Comptes : {len(scenario['utilisateurs'])}",
              "Comptes par type : " + ", ".join(f"{t} {n}" for t, n in sorted(types.items())),
              "Faiblesses plantées : " + ", ".join(f"{c}×{n}" for c, n in sorted(codes.items()))]
    return "\n".join(lignes)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Génère un annuaire AD fictif avec des faiblesses volontaires.")
    parser.add_argument("--config", type=Path, default=RACINE / "config" / "scenario_corvelle.json")
    parser.add_argument("--prenoms", type=Path, default=RACINE / "data" / "prenoms.txt")
    parser.add_argument("--noms", type=Path, default=RACINE / "data" / "noms.txt")
    parser.add_argument("--sortie", type=Path, default=RACINE / "sortie")
    parser.add_argument("--graine", type=int, help="remplace la graine de la configuration")
    parser.add_argument("--version", action="version", version=VERSION)
    args = parser.parse_args(argv)

    try:
        config = json.loads(args.config.read_text(encoding="utf-8"))
        graine = args.graine if args.graine is not None else config.get("graine", 0)
        scenario, corrige = generer(config, charger_liste(args.prenoms), charger_liste(args.noms), graine)
    except (OSError, ValueError, KeyError, RuntimeError) as erreur:
        print(f"Erreur : {erreur}", file=sys.stderr)
        return 1

    chemin_json, chemin_csv = ecrire_sorties(scenario, corrige, args.sortie)
    print(resume(scenario, corrige))
    print(f"\nÉcrit : {chemin_json}\nÉcrit : {chemin_csv}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
