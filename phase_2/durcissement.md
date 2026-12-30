# Lab – Phase 2 – Durcissement et nouvel audit

Corrections appliquées du 23 au 29 décembre 2026, en cinq lots. Point de départ : [Audit initial](audit-initial.md).

## 1. Méthode

- **Le plus grave d'abord** : les trois failles critiques forment le premier lot.
- **Un snapshot avant les changements irréversibles**, comme l'extension du schéma pour LAPS et la corbeille Active Directory.
- **Un contrôle après chaque lot**, avec l'état avant et après.
- **Pas de risque de se bloquer dehors** : les deux nouveaux comptes d'administration ont été essayés avant de retirer les droits des anciens.

## 2. Les cinq lots

### Lot 1 : failles critiques (23 décembre)

| Avant | Après |
| --- | --- |
| Une salariée administratrice du domaine, mot de passe non exigé | Droits retirés, mot de passe exigé |
| Ancien prestataire administrateur du domaine | Compte désactivé, droits retirés |
| Mot de passe de `svc_scan` lisible par tous | Retiré du script et de l'annuaire, puis changé |

**Test** : le lecteur réseau s'ouvre toujours, mais avec le compte de la personne connectée. Vérifié côté serveur avec `smbstatus`.

### Lot 2 : comptes à privilèges (29 décembre)

| Avant | Après |
| --- | --- |
| 6 administrateurs du domaine, dont des comptes du quotidien | 3 : le compte intégré et 2 comptes dédiés, membres de « Utilisateurs protégés » |
| Compte de sauvegarde administrateur du domaine | Droits retirés |
| Support membre de « Opérateurs de compte » | Droit limité à la réinitialisation des mots de passe des salariés |

### Lot 3 : mots de passe, pare-feu, LAPS et partages (29 décembre)

| Avant | Après |
| --- | --- |
| 7 caractères, aucun verrouillage | 14 caractères, verrouillage de 15 minutes après 10 essais |
| Pare-feu coupé sur le réseau du domaine | Actif sur tous les profils |
| Mot de passe administrateur local fixe | LAPS : mot de passe unique, renouvelé tous les 30 jours, chiffré dans l'annuaire |
| PC-001 hors de l'unité visée par la stratégie | Déplacé, verrouillage de session après 15 minutes |
| `Commun` ouvert sans mot de passe, `RH` lisible par tous | Compte obligatoire pour `Commun`, `RH` réservé au service RH |
| Droits 777, signature SMB facultative | Droits limités aux groupes concernés, signature obligatoire |

**Test** : un commercial n'ouvre plus le fichier des salaires, une salariée des RH l'ouvre toujours. Vérifié sur le serveur avec leurs droits, puis depuis PC-001 pour le commercial.

### Lot 4 : comptes restants et serveurs (29 décembre)

- **Anciens salariés** : 5 comptes désactivés et retirés de leurs groupes.
- **Mots de passe** : 63 comptes doivent en changer à la prochaine connexion. Sans cela, la règle des 14 caractères ne s'applique pas aux mots de passe existants.
- **Comptes de service exposés au Kerberoasting** : mots de passe aléatoires de 30 caractères et chiffrement AES.
- **Domaine** : ajout de machines réservé aux administrateurs, corbeille activée, LLMNR coupé, NTLMv1 refusé.
- **SRV-DC01** : 17 catégories d'événements journalisées, spouleur d'impression arrêté.
- **SRV-FIC01** : pare-feu `nftables` et mises à jour automatiques.

### Lot 5 : dernières alertes PingCastle (29 décembre)

| Alerte | Correction |
| --- | --- |
| Le compte Administrateur pouvait être délégué | Marqué « sensible et ne peut pas être délégué » |
| « Administrateurs du schéma » non vide | Groupe vidé, à remplir seulement le temps d'une extension du schéma |
| Sous-réseau du contrôleur de domaine non déclaré | Déclaré dans les sites Active Directory |
| Chemins SYSVOL et NETLOGON non protégés | Authentification mutuelle et intégrité exigées par GPO |

## 3. Nouvel audit

Mêmes outils et mêmes réglages que le 23 décembre.

![Score PingCastle : 60 avant, 30 après quatre lots, 5 après cinq lots](../images/pingcastle-avant-apres.png)

| Outil | Cible | 23 décembre | 29 décembre |
| --- | --- | --- | --- |
| PingCastle, 0 est le mieux | Annuaire | 60 | **5** |
| HardeningKitty, contrôles conformes | SRV-DC01 | 73 sur 362 | 88 sur 362 |
| HardeningKitty, contrôles conformes | PC-001 | 87 sur 438 | 97 sur 438 |
| Lynis, 100 est le mieux | SRV-FIC01 | 64 | 65 |

- **Pourquoi seulement un point de plus pour Lynis ?** Il compare le serveur à un modèle général. Il ne signalait ni le partage ouvert, ni le dossier des salaires, ni les droits 777, donc leur correction ne change pas son score.
- **HardeningKitty et Lynis** ont été relancés après le lot 4, pas après le lot 5.

## 4. Bilan

**21 constats corrigés sur 28**, 3 en partie et 4 non corrigés. Le détail est dans [constats.csv](constats.csv).

Les quatre non corrigés : les comptes partagés, le disque de PC-001 non chiffré, le réseau et le contrôleur de domaine uniques, et le compte dédié aux mises à jour DNS du DHCP. Les trois premiers passent dans l'[analyse de risques](../phase_3/registre-des-risques.csv), le dernier est de gravité faible.

## 5. Problèmes rencontrés

| Problème | Solution |
| --- | --- |
| Test du lecteur réseau trompeur : Windows réutilisait une ancienne connexion | Vérification côté serveur, puis nouvelle session |
| Stratégie de journalisation sans effet malgré un état normal | Mauvais identifiant d'extension dans la GPO, corrigé puis vérifié avec `auditpol` |
| PC-001 ouvrait encore une session avec un mot de passe expiré | Cause probable : identifiants gardés en mémoire sur le poste. Ajouté à l'analyse de risques |

## 6. Limites

- La délégation du support a été contrôlée sur les permissions, pas avec une vraie connexion.
- Un score de 5 ne veut pas dire « sans risque » : PingCastle ne mesure ni le réseau, ni le chiffrement des disques, ni les sauvegardes.
- Les scripts de correction ont été écrits avec Claude, l'assistant d'Anthropic. Ils sont propres à ce lab et ne sont pas publiés.
