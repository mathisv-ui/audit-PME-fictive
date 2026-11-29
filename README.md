# Plan lab – Audit d'une PME fictive

## Objectif
 
Construire le SI d'une PME fictive, l'auditer, le durcir et en tirer un rapport avec des recommandations. Un seul projet qui prouve à la fois la technique (AD, Linux, virtualisation) et la gouvernance (audit, analyse de risques, ISO 27001).

- **Confidentialité** : lab générique. Ne reproduit aucune architecture existante, seul l'aide de l'ia est utilisée et l'inspiration d'audit déjà effectué en cours.

## Matériel et logiciels
  
| Élément | Choix | Coût | Remarque |
| --- | --- | --- | --- |
| Hyperviseur | VMware Workstation Pro | Gratuit | Workstation Pro est gratuit pour un usage personnel depuis mai 2024 et s'installe sur l'OS actuel.|
| Contrôleur de domaine | Windows Server 2025| Gratuit | |
| Poste client | Windows 11 Enterprise  | Gratuit | Microsoft Evaluation Center |
| Serveurs Linux | Debian | Gratuit |  |
| GRC | CISO Assistant, version communautaire | Gratuit | Auto-hébergé sous Docker sur une VM Debian |
 
**RAM prévue (estimation ia)** : contrôleur de domaine 4 Go · poste Windows 4 Go · serveur Debian 2 Go · VM CISO Assistant 4 Go. Total d'environ 14 Go.

## Les trois phases
 
| Phase | Contenu | Livrable |
| --- | --- | --- |
| **1. Construire** | Réseau isolé, contrôleur de domaine AD (domaine fictif), poste Windows joint au domaine, serveur Debian, utilisateurs et groupes réalistes, GPO de base. Configuration volontairement « standard », avec des faiblesses typiques d'une PME. | Schéma d'architecture, documentation d'installation |
| **2. Auditer et durcir** | Audit initial de l'AD avec des outils gratuits, liste des constats classés par gravité, durcissement (politique de mots de passe, comptes à privilèges, LAPS, GPO de sécurité), nouvel audit. | Rapport d'audit avant/après, avec un score ou des indicateurs |
| **3. Gouverner** | Analyse de risques de la PME fictive, registre des risques, rapprochement avec les mesures de l'annexe A de l'ISO 27001 dans CISO Assistant, plan d'action priorisé. | Registre des risques, plan d'action, synthèse pour la direction |
