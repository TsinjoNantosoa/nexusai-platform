[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$BackupPath,
    [Parameter(Mandatory = $true)]
    [string]$TargetContainer,
    [string]$Database = "nexusai",
    [string]$DatabaseUser = "nexusai",
    [switch]$OwnerApproved
)
$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest
if (-not $OwnerApproved) {
    throw "Refusing restore: rerun with -OwnerApproved after confirming the target is disposable."
}
if ($TargetContainer -notmatch '^nexusai-recovery[-_]') {
    throw "TargetContainer must use the nexusai-recovery- prefix."
}
if ($TargetContainer -match 'phase3|development|production|staging|owner') {
    throw "Refusing a target name associated with a non-recovery environment."
}
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw "Docker CLI is required."
}
$resolved = (Resolve-Path -LiteralPath $BackupPath).Path
if ((Get-Item -LiteralPath $resolved).PSIsContainer) {
    throw "BackupPath must be a file."
}
$running = (& docker inspect --format="{{.State.Running}}" $TargetContainer 2>$null)
if ($LASTEXITCODE -ne 0 -or $running -ne "true") {
    throw "The isolated target container must already exist and be running. This script never creates or replaces it."
}
$hash = (Get-FileHash -LiteralPath $resolved -Algorithm SHA256).Hash
Write-Verbose "Restoring backup with SHA256 $hash to explicitly isolated target $TargetContainer."

Get-Content -LiteralPath $resolved -AsByteStream -ReadCount 0 |
    & docker exec -i $TargetContainer pg_restore --no-owner --no-acl --exit-on-error --dbname=$Database --username=$DatabaseUser
if ($LASTEXITCODE -ne 0) {
    throw "pg_restore failed."
}
[PSCustomObject]@{
    backup_path = $resolved
    sha256 = $hash
    target_container = $TargetContainer
    target_database = $Database
    destructive_owner_database_operation = $false
}
