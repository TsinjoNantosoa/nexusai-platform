[CmdletBinding()]
param(
    [switch]$RunDockerConfig,
    [switch]$RunStagingConfig,
    [switch]$RunSecretPatternScan
)
$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest
if ($RunDockerConfig) {
    & docker compose config -q
    if ($LASTEXITCODE -ne 0) { throw "Development Compose validation failed." }
}
if ($RunStagingConfig) {
    $env:NEXUSAI_DB_PASSWORD = "synthetic-only"
    $env:NEXUSAI_ALLOWED_ORIGINS = "https://staging.example.invalid"
    $env:NEXUSAI_TRUSTED_HOSTS = "staging.example.invalid,backend,frontend"
    $env:NEXUSAI_FRONTEND_BASE_URL = "https://staging.example.invalid"
    & docker compose --file compose.staging.yaml config -q
    if ($LASTEXITCODE -ne 0) { throw "Staging Compose validation failed." }
}

if ($RunSecretPatternScan) {
    $patterns = 'sk_live_[A-Za-z0-9]{20,}|rk_live_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|-----BEGIN ([A-Z]+ )?PRIVATE KEY-----'
    $matches = git grep -n -I -E $patterns -- ':!*.md'
    if ($LASTEXITCODE -eq 0 -and $matches) {
        throw "Potential secret pattern detected. Review the matching paths without printing secret values."
    }
}

Write-Output "Infrastructure validation checks completed without changing services or databases."
