[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$BackupPath,
    [string]$ExpectedSha256,
    [string]$PgRestoreCommand = "pg_restore",
    [string]$DockerImage = "postgres:16.6-alpine@sha256:1d04b9ba1d4996401f2552b51beda8187f175c0645c091e4781134fc9c9a3eef"
)
$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest
$resolved = (Resolve-Path -LiteralPath $BackupPath).Path
$item = Get-Item -LiteralPath $resolved
if (-not $item.PSIsContainer -and $item.Length -le 0) {
    throw "The backup file is empty."
}
$hash = (Get-FileHash -LiteralPath $resolved -Algorithm SHA256).Hash
if ($ExpectedSha256 -and $hash -ne $ExpectedSha256.ToUpperInvariant()) {
    throw "SHA256 mismatch."
}
$catalog = $null
$nativeCommand = Get-Command $PgRestoreCommand -ErrorAction SilentlyContinue
if ($nativeCommand) {
    try {
        $catalog = @(& $PgRestoreCommand --list -- $resolved 2>$null)
        if ($LASTEXITCODE -ne 0) {
            $catalog = $null
        }
    }
    catch {
        $catalog = $null
    }
}
if ($null -eq $catalog) {
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
        throw "pg_restore is unavailable or blocked and Docker is not installed; no database was modified."
    }
    $parent = Split-Path -Parent $resolved
    $leaf = Split-Path -Leaf $resolved
    $catalog = @(& docker run --rm --volume "${parent}:/backup:ro" $DockerImage pg_restore --list "/backup/$leaf")
    if ($LASTEXITCODE -ne 0) {
        throw "pg_restore catalog validation failed in both native and Docker modes."
    }
}
$entryCount = @($catalog | Where-Object { $_ -and $_ -notmatch '^\s*;' }).Count

[PSCustomObject]@{
    backup_path = $resolved
    size_bytes = $item.Length
    sha256 = $hash
    catalog_entries = $entryCount
    restore_performed = $false
}
