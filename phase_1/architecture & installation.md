# Lab – Phase 1 – Architecture et installation
 
Document de conception, mis à jour après l'installation des 22 et 23 décembre 2026.
 
## 1. L'entreprise fictive
 
| Élément | Valeur |
| --- | --- |
| Entreprise | **Corvelle SAS**, fabricant de luminaires, 60 salariés (fictive, sans lien avec un employeur réel) |
| Domaine AD | `corvelle.internal` |
| Nom NetBIOS | `CORVELLE` |
| Pourquoi `.internal` | Suffixe réservé par l'ICANN en juillet 2024 pour les réseaux privés : il ne sera jamais attribué sur Internet. On évite `.local`, réservé au multicast DNS. |
 
## 2. Choix de l'hyperviseur
 
**VMware Workstation Pro** (version 26H1),  
Raisons : déjà connu, aucune réinstallation de l'hôte, snapshots pour l'état « avant / après »
 
## 3. Schéma d'architecture
 
```mermaid
flowchart TB
    internet((Internet))
    subgraph hote["Hôte Windows · VMware Workstation Pro"]
        nat["NAT VMware (VMnet8)<br/>passerelle et relais DNS : 10.10.10.2"]
        subgraph lan["LAN Corvelle · 10.10.10.0/24 · réseau plat (faiblesse volontaire)"]
            dc["SRV-DC01 · 10.10.10.10<br/>Windows Server 2025<br/>AD DS, DNS, DHCP"]
            fic["SRV-FIC01 · 10.10.10.20<br/>Debian 13 · Samba membre du domaine<br/>partages des services"]
            pc["PC-001 · DHCP 10.10.10.100-150<br/>Windows 11 Enterprise<br/>poste d'un salarié"]
            grc["GRC-AUDIT01 · 10.10.10.50<br/>Debian 13 · Docker · CISO Assistant<br/>outil de l'auditeur, hors domaine"]
        end
    end
    internet --- nat
    nat --- dc
    nat --- fic
    nat --- pc
    nat --- grc
    pc -. "ouverture de session, GPO, DNS" .-> dc
    fic -. "authentification des utilisateurs" .-> dc
    pc -. "partages SMB" .-> fic
```
 
**Périmètre audité en phase 2** : SRV-DC01, PC-001, SRV-FIC01. **GRC-AUDIT01** est l'outil de l'auditeur : il est sur le même réseau par commodité, mais hors du domaine et hors périmètre.
 
## 4. Plan d'adressage
 
Un seul sous-réseau : c'est réaliste pour une PME de 60 personnes (absence de segmentation).
 
| Adresse ou plage | Usage |
| --- | --- |
| 10.10.10.0/24 | LAN Corvelle (réseau VMnet8 de VMware) |
| 10.10.10.1 | Carte réseau virtuelle de l'hôte (réservée par VMware) |
| 10.10.10.2 | Passerelle NAT et relais DNS de VMware |
| 10.10.10.10 | **SRV-DC01** : contrôleur de domaine, DNS, DHCP |
| 10.10.10.11 – 19 | Réservé (second contrôleur éventuel) |
| 10.10.10.20 | **SRV-FIC01** : serveur de fichiers Debian |
| 10.10.10.21 – 49 | Réservé serveurs (SIEM Wazuh facultatif : 10.10.10.30) |
| 10.10.10.50 | **GRC-AUDIT01** : CISO Assistant |
| 10.10.10.100 – 150 | Étendue DHCP des postes (servie par SRV-DC01) |
 
**DNS** : toutes les machines du domaine utilisent 10.10.10.10. Le DC transfère les requêtes externes vers 10.10.10.2.
 
## 5. Les machines virtuelles
 
| VM | Système | vCPU | RAM | Disque | IP |
| --- | --- | --- | --- | --- | --- |
| SRV-DC01 | Windows Server 2025 Standard Évaluation, Expérience de bureau (FR) | 2 | 4 Go | 60 Go | 10.10.10.10 fixe |
| PC-001 | Windows 11 Enterprise 26H2 Évaluation (FR) | 2 | 4 Go | 80 Go | DHCP |
| SRV-FIC01 | Debian 13, sans interface graphique | 2 | 2 Go | 40 Go | 10.10.10.20 fixe |
| GRC-AUDIT01 | Debian 13 + Docker | 2 | 4 Go | 40 Go | 10.10.10.50 fixe |
 
 
**Durées d'évaluation** : Windows Server 2025, 180 jours, à activer en ligne dans les 10 premiers jours. Windows 11 Enterprise, 90 jours 

## 6. Préparer VMware Workstation Pro
 
1. **Télécharger** Workstation Pro, puis les ISO : Windows Server 2025 et Windows 11 Enterprise, Debian 13 « netinst ».
2. **Vérifier les ISO**.
3. **Configurer le réseau VMnet8** :
   - *Subnet IP* : `10.10.10.0`, *Subnet mask* : `255.255.255.0` ;
   - *NAT Settings* : vérifier que la passerelle est `10.10.10.2` ;
4. **Attention** : VMware n'a qu'un réseau NAT.
5. **Ne jamais utiliser le mode Bridged** pour le lab. En NAT, elles sortent vers Internet (mises à jour, activation, Docker) sans être visibles sur le réseau.
