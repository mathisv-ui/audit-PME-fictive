# generateur-ad

Génère l'annuaire Active Directory d'une **PME fictive**, avec des **faiblesses de sécurité volontaires et paramétrables**, pour s'entraîner à l'audit AD dans un lab isolé.

> ⚠️ **Lab uniquement.** Ce projet crée des comptes volontairement mal configurés. Le script d'import refuse de s'exécuter si le domaine ne se termine pas par `.internal`, s'il ne correspond pas au scénario, ou s'il contient déjà plus de 200 comptes.

## Le problème

Pour auditer un Active Directory, il faut un annuaire réaliste : des services, des dizaines de comptes, et les erreurs qu'on retrouve vraiment en PME (trop d'admins du domaine, comptes de service à privilèges, anciens salariés encore actifs…). Créer tout cela à la main est long, et on ne sait plus ensuite quelles faiblesses on a plantées.

Ce projet génère l'annuaire **et son corrigé** : la liste exacte des faiblesses plantées, pour mesurer ce que l'audit détecte réellement.

## Fonctionnement

```text
config/scenario_corvelle.json ──► generer_scenario.py ──► sortie/scenario.json ──► Appliquer-Scenario.ps1 ──► Active Directory du lab
  (entreprise, services,           (Python, stdlib,       sortie/corrige_faiblesses.csv   (PowerShell, sur le DC)
   faiblesses voulues)              sur n'importe quel PC)  (le corrigé de l'audit)
```

- **`generer_scenario.py`** (Python 3.10+, bibliothèque standard uniquement) : construit les OU, groupes et comptes à partir de la configuration, avec une graine aléatoire pour un résultat **reproductible**. Il ne produit **aucun mot de passe**.
- **`powershell/Appliquer-Scenario.ps1`** (Windows PowerShell 5.1, module ActiveDirectory présent sur tout contrôleur de domaine) : importe le scénario. Les mots de passe sont générés **au moment de l'import** et écrits dans un fichier local **hors du dépôt**.

## Installation

```powershell
git clone https://github.com/mathisv-ui/audit-PME-fictive.git
cd audit-PME-fictive/scripts/generateur-ad
python -m unittest discover -s tests     # 12 tests, aucune dépendance à installer
```

## Utilisation

**1. Générer le scénario** (sur l'hôte ou n'importe quel PC) :

```powershell
python generer_scenario.py                       # configuration par défaut
python generer_scenario.py --graine 42           # autre tirage, même structure
python generer_scenario.py --config config\ma_pme.json --sortie sortie
```

**2. Importer sur le contrôleur de domaine du lab**, après un snapshot de la VM. Copier `scenario.json` et le dossier `powershell\` sur le DC, puis dans un PowerShell administrateur :

```powershell
.\Appliquer-Scenario.ps1 -Scenario C:\Lab\scenario.json -WhatIf   # simulation
.\Appliquer-Scenario.ps1 -Scenario C:\Lab\scenario.json           # import réel
```

Si Windows bloque le script : `Unblock-File .\Appliquer-Scenario.ps1`.

## Exemple de sortie

```text
Domaine : corvelle.internal  (graine 2026)
OU : 17   Groupes : 9   Comptes : 73
Comptes par type : ancien_salarie 5, partage 3, prestataire 1, salarie 60, service 4
Faiblesses plantées : D01×1, D02×1, D03×1, D04×1, D05×1, D06×1, F01×3, F02×17, F03×1, F04×2, F05×1, F06×2, F07×2, F08×5, F09×3, F10×3, F11×1, F12×1, F13×19
```

Un exemple complet est dans [`exemples/`](exemples/).

## Faiblesses générées

| Code | Faiblesse | Paramètre |
| --- | --- | --- |
| F01 | Compte nominatif du quotidien membre de « Admins du domaine » | services et responsables concernés |
| F02 | Mot de passe qui n'expire jamais | taux |
| F03 | Compte de service membre de « Admins du domaine » | `comptes_service` |
| F04 | Compte de service avec SPN et mot de passe faible | `comptes_service` |
| F05 | Pré-authentification Kerberos désactivée | nombre |
| F06 | Mot de passe non requis (PASSWD_NOTREQD) | nombre |
| F07 | Mot de passe en clair dans la description | nombre |
| F08 | Ancien salarié toujours actif | nombre |
| F09 | Compte générique partagé | `comptes_partages` |
| F10 | Compte dans le conteneur par défaut « Users » | nombre |
| F11 | Groupe de support dans « Opérateurs de compte » | oui / non |
| F12 | Prestataire resté admin du domaine | oui / non |
| F13 | Mot de passe faible sur un motif prévisible | taux |

Les codes **D01 à D06** du corrigé ne sont pas créés par le script : ce sont des faiblesses présentes **par défaut** dans un domaine neuf (politique de mot de passe, `MachineAccountQuota`, absence de LAPS…), documentées pour que le corrigé soit complet. À vérifier dans la VM avant de les reporter.

## Sécurité du projet

- Aucun mot de passe dans le code ni dans `scenario.json`. Les mots de passe sont générés sur le DC et écrits dans `Documents\lab-identifiants.csv`. Le script refuse un chemin situé dans le dépôt, et le `.gitignore` exclut `*identifiants*`.
- Les **motifs de mots de passe faibles** (`Hiver2026!`…) sont volontairement visibles dans le script : ils *sont* la faiblesse simulée, et ne protègent rien de réel.
- Les noms et prénoms sont tirés au hasard dans des listes de noms courants : toute ressemblance avec une personne réelle est fortuite.
- Le projet ne contient aucun code d'exploitation : il sert à **planter** puis **détecter** des faiblesses.

## Limites

- **L'inactivité ne se simule pas** : `lastLogonTimestamp` est géré par le système et `pwdLastSet` ne s'antidate pas. Les anciens salariés (F08) sont donc repérables par leur OU et leur description, pas par leur date de dernière connexion.
- **Les mots de passe faibles (F13) sont difficiles à détecter** avec un audit en lecture seule des attributs : il faudrait analyser les empreintes de mots de passe, ce qui sort du cadre de ce projet.
- Le script PowerShell n'a pas de tests automatisés : il se teste avec `-WhatIf`, puis sur un snapshot. En simulation, les appartenances aux groupes ne sont pas simulées.
- Pas de suppression : pour repartir de zéro, restaurer le snapshot.

## Licence

MIT, voir [LICENSE](LICENSE).
