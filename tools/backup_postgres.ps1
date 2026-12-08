[CmdletBinding()]
param(
    [switch]$OwnerApproved,
    [string]$Container = "nexusai-phase3-stripe-postgres-1",
    [string]$Database = "nexusai",
    [string]$DatabaseUser = "nexusai",
    [string]$OutputDirectory = (Join-Path $HOME "nexusai-backups")
)
$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest
if (-not $OwnerApproved) {
    throw "Refusing backup: rerun with -OwnerApproved after confirming the target and retention policy."
}
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw "Docker CLI is required."
}
$repositoryRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot ".."))
$resolvedOutput = [IO.Path]::GetFullPath($OutputDirectory)
$repositoryPrefix = $repositoryRoot + [IO.Path]::DirectorySeparatorChar
if ($resolvedOutput.Equals($repositoryRoot, [StringComparison]::OrdinalIgnoreCase) -or
    $resolvedOutput.StartsWith($repositoryPrefix, [StringComparison]::OrdinalIgnoreCase)) {
    throw "Backup output must be outside the Git repository."
}
New-Item -ItemType Directory -Force -Path $resolvedOutput | Out-Null

$running = (& docker inspect --format="{{.State.Running}}" $Container 2>$null)
if ($LASTEXITCODE -ne 0 -or $running -ne "true") {
    throw "Refusing backup: the explicitly named PostgreSQL container is not running."
}
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$fileName = "nexusai-$Database-$stamp.dump"
$destination = Join-Path $resolvedOutput $fileName
$containerDump = "/tmp/$fileName"

try {
    & docker exec $Container pg_dump --format=custom --no-owner --no-acl --file=$containerDump --username=$DatabaseUser --dbname=$Database
    if ($LASTEXITCODE -ne 0) {
        throw "pg_dump failed."
    }
    & docker cp "${Container}:$containerDump" $destination
    if ($LASTEXITCODE -ne 0) {
        throw "docker cp failed."
    }
}
finally {
    & docker exec $Container rm -f $containerDump 2>$null | Out-Null
}

$hash = Get-FileHash -LiteralPath $destination -Algorithm SHA256
$item = Get-Item -LiteralPath $destination
[PSCustomObject]@{
    backup_path = $item.FullName
    size_bytes = $item.Length
    sha256 = $hash.Hash
    source_container = $Container
    source_database = $Database
    created_utc = $item.CreationTimeUtc.ToString("o")
}
