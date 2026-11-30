#Requires -Version 5.1
#Requires -Modules ActiveDirectory
<#
.SYNOPSIS
    Importe dans l'Active Directory du lab un scénario produit par generer_scenario.py.

.DESCRIPTION
    À exécuter UNIQUEMENT sur le contrôleur de domaine du lab, en administrateur du
    domaine, après avoir pris un snapshot de la VM.

    Le script crée les OU, les groupes et les comptes du scénario, puis applique les
    faiblesses volontaires (indicateurs de compte, SPN, groupes à privilèges).
    Il ne supprime rien et ignore les objets qui existent déjà.

    Les mots de passe sont générés ici, au moment de l'import. Ils sont écrits dans un
    fichier CSV local, HORS du dépôt Git, pour pouvoir ouvrir des sessions de test.

    Garde-fous : le domaine doit se terminer par .internal, correspondre au scénario,
    et ne pas contenir déjà beaucoup de comptes.

.PARAMETER Scenario
    Chemin du fichier scenario.json.

.PARAMETER FichierIdentifiants
    Fichier CSV local où écrire les identifiants générés. Refusé s'il est dans le dépôt.

.PARAMETER MaxComptesExistants
    Au-delà de ce nombre de comptes déjà présents, le script refuse de s'exécuter.

.EXAMPLE
    .\Appliquer-Scenario.ps1 -Scenario C:\Lab\scenario.json -WhatIf
    Simulation : affiche ce qui serait créé, sans rien modifier.

.EXAMPLE
    .\Appliquer-Scenario.ps1 -Scenario C:\Lab\scenario.json
#>
[CmdletBinding(SupportsShouldProcess)]
param(
    [Parameter(Mandatory)]
    [ValidateScript({ Test-Path -LiteralPath $_ -PathType Leaf })]
    [string]$Scenario,

    [string]$FichierIdentifiants = (Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'lab-identifiants.csv'),

    [int]$MaxComptesExistants = 200
)

$ErrorActionPreference = 'Stop'
Import-Module ActiveDirectory
$simulation = [bool]$WhatIfPreference

# ------------------------------------------------------------------ garde-fous
$s = Get-Content -LiteralPath $Scenario -Raw -Encoding UTF8 | ConvertFrom-Json
$domaine = Get-ADDomain

if (-not $domaine.DNSRoot.EndsWith('.internal')) {
    throw "Domaine '$($domaine.DNSRoot)' : ce script ne s'exécute que dans un domaine de lab en .internal."
}
if ($domaine.DNSRoot -ne $s.domaine_dns) {
    throw "Le scénario vise '$($s.domaine_dns)' mais ce contrôleur appartient à '$($domaine.DNSRoot)'."
}
$nbComptes = @(Get-ADUser -Filter * -ResultSetSize ($MaxComptesExistants + 1)).Count
if ($nbComptes -gt $MaxComptesExistants) {
    throw "L'annuaire contient déjà plus de $MaxComptesExistants comptes : ce n'est probablement pas le lab."
}
$racineDepot = Split-Path -Parent $PSScriptRoot
$cible = [IO.Path]::GetFullPath($FichierIdentifiants)
if ($cible.StartsWith($racineDepot, [StringComparison]::OrdinalIgnoreCase)) {
    throw "Le fichier d'identifiants ne doit pas être dans le dépôt ($racineDepot)."
}

# Groupes à privilèges résolus par SID : fonctionne avec un Windows Server en français
# (« Admins du domaine ») comme en anglais (« Domain Admins »).
$sid = $domaine.DomainSID.Value
$privilegies = @{
    'ADMINS_DU_DOMAINE'        = "$sid-512"
    'OPERATEURS_DE_COMPTE'     = 'S-1-5-32-548'
    'OPERATEURS_DE_SAUVEGARDE' = 'S-1-5-32-551'
}
$cles = @($s.utilisateurs | ForEach-Object { $_.groupes_privilegies }) +
        @($s.groupes | ForEach-Object { $_.groupes_privilegies }) | Where-Object { $_ } | Sort-Object -Unique
foreach ($cle in $cles) {
    if (-not $privilegies.ContainsKey($cle)) { throw "Groupe à privilèges inconnu dans le scénario : $cle" }
}

# ------------------------------------------------------------------ fonctions
$generateur = [System.Security.Cryptography.RandomNumberGenerator]::Create()

function Get-IndexAleatoire([int]$Max) {
    # Entier aléatoire dans [0, Max[ tiré d'un générateur cryptographique
    $octets = New-Object byte[] 4
    $generateur.GetBytes($octets)
    return [int]([BitConverter]::ToUInt32($octets, 0) % [uint32]$Max)
}

function New-MotDePasseFort([int]$Longueur = 20) {
    # Au moins un caractère de chaque classe, puis mélange (Fisher-Yates)
    $classes = @('ABCDEFGHJKLMNPQRSTUVWXYZ', 'abcdefghijkmnopqrstuvwxyz', '23456789', '!#%+-=?@_')
    $tous = -join $classes
    $car = New-Object System.Collections.Generic.List[char]
    foreach ($c in $classes) { $car.Add($c[(Get-IndexAleatoire $c.Length)]) }
    while ($car.Count -lt $Longueur) { $car.Add($tous[(Get-IndexAleatoire $tous.Length)]) }
    for ($i = $car.Count - 1; $i -gt 0; $i--) {
        $j = Get-IndexAleatoire ($i + 1)
        $tmp = $car[$i]; $car[$i] = $car[$j]; $car[$j] = $tmp
    }
    return -join $car
}

function New-MotDePasseFaible([string]$Entreprise) {
    # Faiblesse F13 : motifs prévisibles et souvent réutilisés, comme dans beaucoup de PME.
    # Ils respectent la complexité par défaut de Windows, c'est tout le problème.
    $annee = (Get-Date).Year
    $motifs = @(
        ('Hiver{0}!' -f $annee),
        ('{0}{1}' -f $Entreprise, $annee),
        ('Bienvenue{0}!' -f $annee),
        'Azerty123!'
    )
    return $motifs[(Get-IndexAleatoire $motifs.Count)]
}

function Get-DnOU($Chemin) {
    # ['Corvelle','Utilisateurs','RH'] -> OU=RH,OU=Utilisateurs,OU=Corvelle,DC=corvelle,DC=internal
    # $null -> conteneur par défaut CN=Users (faiblesse F10)
    if ($null -eq $Chemin) { return $domaine.UsersContainer }
    $dn = $domaine.DistinguishedName
    foreach ($nom in $Chemin) { $dn = "OU=$nom,$dn" }
    return $dn
}

function Add-Membre([string]$Groupe, [string]$Membre) {
    try { Add-ADGroupMember -Identity $Groupe -Members $Membre }
    catch { Write-Warning "Ajout de '$Membre' dans '$Groupe' impossible : $($_.Exception.Message)" }
}

$compteurs = [ordered]@{ 'OU' = 0; 'Groupes' = 0; 'Comptes' = 0; 'Déjà présents' = 0 }

# ------------------------------------------------------------------ 1. OU
foreach ($chemin in $s.ous) {
    $dn = Get-DnOU $chemin
    if ([adsi]::Exists("LDAP://$dn")) { $compteurs['Déjà présents']++; continue }
    $parent = $dn.Substring($dn.IndexOf(',') + 1)
    New-ADOrganizationalUnit -Name $chemin[-1] -Path $parent
    $compteurs['OU']++
}

# ------------------------------------------------------------------ 2. Groupes
foreach ($g in $s.groupes) {
    if (Get-ADGroup -LDAPFilter "(sAMAccountName=$($g.nom))") { $compteurs['Déjà présents']++; continue }
    New-ADGroup -Name $g.nom -SamAccountName $g.nom -GroupScope Global -GroupCategory Security `
        -Path (Get-DnOU $g.ou) -Description $g.description
    $compteurs['Groupes']++
}

# ------------------------------------------------------------------ 3. Comptes
$identifiants = New-Object System.Collections.Generic.List[object]
$crees = New-Object System.Collections.Generic.List[object]

foreach ($u in $s.utilisateurs) {
    if (Get-ADUser -LDAPFilter "(sAMAccountName=$($u.login))") { $compteurs['Déjà présents']++; continue }

    if ($u.mdp_classe -eq 'faible') { $mdp = New-MotDePasseFaible $s.entreprise }
    else { $mdp = New-MotDePasseFort }

    $params = @{
        Name                 = $u.nom_affiche
        DisplayName          = $u.nom_affiche
        SamAccountName       = $u.login
        UserPrincipalName    = "$($u.login)@$($domaine.DNSRoot)"
        Path                 = (Get-DnOU $u.ou)
        # Conversion en clair assumée : mot de passe de lab généré à l'instant
        AccountPassword      = (ConvertTo-SecureString $mdp -AsPlainText -Force)
        Enabled              = $true
        PasswordNeverExpires = [bool]$u.mdp_n_expire_jamais      # F02
        PasswordNotRequired  = [bool]$u.mdp_non_requis           # F06
        CannotChangePassword = [bool]$u.mdp_non_modifiable       # comptes partagés
    }
    if ($u.prenom)      { $params.GivenName = $u.prenom }
    if ($u.nom)         { $params.Surname = $u.nom }
    if ($u.service)     { $params.Department = $u.service }
    if ($u.fonction)    { $params.Title = $u.fonction }
    if ($u.description) { $params.Description = $u.description.Replace('{MDP}', $mdp) }   # F07
    if ($u.spn)         { $params.ServicePrincipalNames = [string[]]$u.spn }             # F04

    New-ADUser @params
    $compteurs['Comptes']++
    $crees.Add($u)
    $identifiants.Add([pscustomobject]@{ login = $u.login; mot_de_passe = $mdp; classe = $u.mdp_classe })
}

# ------------------------------------------------------------------ 4. Indicateurs et groupes
if ($simulation) {
    Write-Host "[Simulation] Pré-authentification et appartenances aux groupes non simulées :" `
               "les comptes n'existent pas encore."
}
else {
    foreach ($u in $crees) {
        if ($u.sans_preauth_kerberos) {                                                    # F05
            Set-ADAccountControl -Identity $u.login -DoesNotRequirePreAuth $true
        }
        foreach ($g in $u.groupes) { Add-Membre $g $u.login }
        foreach ($p in $u.groupes_privilegies) { Add-Membre $privilegies[$p] $u.login }  # F01, F03, F12
    }
    foreach ($g in $s.groupes) {
        foreach ($p in $g.groupes_privilegies) { Add-Membre $privilegies[$p] $g.nom }    # F11
    }
}

# ------------------------------------------------------------------ 5. Identifiants et bilan
if ($identifiants.Count -gt 0 -and -not $simulation) {
    $identifiants | Export-Csv -LiteralPath $cible -NoTypeInformation -Encoding UTF8 -Delimiter ';' -Append
    Write-Warning "Identifiants écrits dans $cible. Ne jamais copier ce fichier dans le dépôt Git."
}

Write-Host ''
Write-Host "Bilan pour $($domaine.DNSRoot)$(if ($simulation) { ' (simulation)' })"
foreach ($ligne in $compteurs.GetEnumerator()) { Write-Host ('  {0,-15} {1}' -f $ligne.Key, $ligne.Value) }
