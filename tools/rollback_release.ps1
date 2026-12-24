[CmdletBinding()]
param(
    [string]$ComposeFile = "compose.staging.yaml",
    [string]$ProjectName = "nexusai-staging",
    [Parameter(Mandatory = $true)]
    [string]$BackendImage,
    [Parameter(Mandatory = $true)]
    [string]$FrontendImage,
    [switch]$OwnerApproved,
    [switch]$Apply
)
$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest
foreach ($image in @($BackendImage, $FrontendImage)) {
    if ($image -notmatch '@sha256:[0-9a-fA-F]{64}$') {
        throw "Rollback images must be immutable digest references."
    }
}
if ($Apply -and -not $OwnerApproved) {
    throw "Refusing rollback: -Apply requires explicit -OwnerApproved."
}
if (-not (Test-Path -LiteralPath $ComposeFile)) {
    throw "ComposeFile was not found."
}
$plan = [PSCustomObject]@{
    compose_file = (Resolve-Path -LiteralPath $ComposeFile).Path
    project = $ProjectName
    backend_image = $BackendImage
    frontend_image = $FrontendImage
    database_action = "none; never downgrade schema during an image rollback"
    mode = if ($Apply) { "owner-approved-local-compose-apply" } else { "dry-run" }
}
$plan | ConvertTo-Json -Depth 3

if (-not $Apply) {
    Write-Output "Dry run only. Review the immutable digests and migration compatibility before any owner-approved apply."
    exit 0
}
$env:NEXUSAI_BACKEND_IMAGE = $BackendImage
$env:NEXUSAI_FRONTEND_IMAGE = $FrontendImage
& docker compose --project-name $ProjectName --file $ComposeFile up -d --no-build backend frontend
if ($LASTEXITCODE -ne 0) {
    throw "Compose rollback failed."
}
