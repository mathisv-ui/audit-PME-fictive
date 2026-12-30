# Lab – Phase 2 – Audit initial

Audit du 23 décembre 2026, **avant toute correction**. La suite est dans [Durcissement et nouvel audit](durcissement.md).

## 1. Cadrage

| Élément | Choix |
| --- | --- |
| Périmètre | Domaine `corvelle.internal`, SRV-DC01, PC-001, SRV-FIC01 |
| Hors périmètre | GRC-AUDIT01 (outil de l'auditeur), PC hôte, VMware |
| Principe | Lecture seule : aucun réglage audité n'est modifié |
| Retour arrière | Snapshot des trois machines avant et après l'audit |

## 2. Outils et comptes utilisés

| Outil | Cible | Compte utilisé |
| --- | --- | --- |
| PingCastle 4.1.3 | Annuaire | Un salarié sans droits particuliers |
| HardeningKitty 0.9.4, mode `Audit` | SRV-DC01 et PC-001 | Administrateur de chaque machine |
| Lynis 3.1.7 | SRV-FIC01 | `root` |
| Contrôles manuels (PowerShell, `testparm`, `smbclient`) | Les trois machines | Selon la machine |

- **Pourquoi un simple salarié pour PingCastle ?** Tout utilisateur du domaine peut lire presque tout l'annuaire. Un attaquant qui vole un seul mot de passe voit donc les mêmes faiblesses.
- **Pourquoi un administrateur local sur PC-001 ?** Une session d'administrateur du domaine sur un poste peut y laisser des identifiants récupérables.
- **Pourquoi des contrôles manuels ?** Un outil a des oublis et des faux positifs. La preuve vient de la vérification.

## 3. Scores de départ

| Outil | Cible | Résultat |
| --- | --- | --- |
| PingCastle, 0 est le mieux | Annuaire | **60 sur 100** |
| HardeningKitty | SRV-DC01 | **73 contrôles conformes sur 362** |
| HardeningKitty | PC-001 | **87 contrôles conformes sur 438** |
| Lynis, 100 est le mieux | SRV-FIC01 | **64 sur 100** |

Le score de PingCastle est celui de la plus mauvaise de ses quatre catégories, pas une moyenne.

## 4. Constats

28 constats : 3 critiques, 10 élevés, 13 moyens et 2 faibles. La gravité est un jugement d'auditeur, pas une note donnée par les outils.

**Liste complète, avec les preuves et les corrections : [constats.csv](constats.csv).**

Les trois constats critiques :

| Constat | Preuve |
| --- | --- |
| Une salariée est administratrice du domaine, et son compte n'exige pas de mot de passe | `Get-ADUser`, confirmé par PingCastle |
| Un ancien prestataire est encore administrateur du domaine, près de 18 mois après la fin de son contrat | `Get-ADGroupMember`, description du compte |
| Le mot de passe d'un compte de service est lisible par tous | Description du compte et script de connexion |

**Points conformes** : SMBv1 absent, signature SMB exigée sur le contrôleur de domaine, Defender actif et à jour sur PC-001, transferts de zone DNS refusés.

## 5. Ce que les outils ont trouvé, et manqué

Le [générateur d'annuaire](../scripts/generateur-ad/README.md) fournit un corrigé de 19 types de faiblesses. Il a été ouvert seulement après les mesures.

| | PingCastle seul | Avec les contrôles manuels |
| --- | --- | --- |
| Trouvées | 5 | 15 |
| Trouvées en partie | 5 | 0 |
| Connues, sans mesure | 0 | 2 |
| Manquées | 9 | 2 |

- **Les deux manquées** : des comptes rangés hors de leur unité d'organisation, vus seulement après lecture du corrigé, et des mots de passe faibles, qu'aucun outil utilisé ne teste.
- **Un faux positif** : HardeningKitty signalait SMBv1 actif sur SRV-DC01. `Get-SmbServerConfiguration` et `Get-WindowsFeature` ont montré le contraire.

## 6. Limites

- Les faiblesses étaient connues d'avance, l'audit n'est donc pas aveugle.
- La liste HardeningKitty utilisée vise Windows 11 25H2, alors que PC-001 est en 26H2.
- La solidité réelle des mots de passe n'a pas été testée.
- Les rapports bruts des outils ne sont pas publiés, seulement les scores et les constats reformulés.
