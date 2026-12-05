[CmdletBinding()]
param(
    [switch]$OwnerApproved,
    [switch]$BudgetApproved,
    [switch]$SkipFrontend
)

$ErrorActionPreference = "Stop"

if ($OwnerApproved -ne $BudgetApproved) {
    throw "OwnerApproved and BudgetApproved must be supplied together."
}

$activateOpenAI = $OwnerApproved -and $BudgetApproved
if ($activateOpenAI -and [string]::IsNullOrWhiteSpace($env:NEXUSAI_OPENAI_API_KEY)) {
    throw "NEXUSAI_OPENAI_API_KEY must be injected into this owner-controlled process without displaying it."
}

$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$composeFile = Join-Path $root "compose.phase4b-demo.yaml"
$openAIFile = Join-Path $root "compose.phase4b-demo.openai.yaml"
$project = "nexusai-phase4b-demo"
$composeArgs = @("--project-name", $project, "-f", $composeFile)
if ($activateOpenAI) {
    $composeArgs += @("-f", $openAIFile)
}
$composeArgs += @("up", "-d", "--build", "postgres", "backend", "ai-recovery")

& docker compose @composeArgs
if ($LASTEXITCODE -ne 0) {
    throw "The isolated Phase 4B runtime could not be started."
}

$ready = $false
for ($attempt = 1; $attempt -le 30; $attempt++) {
    try {
        $response = Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:8104/health/ready" -TimeoutSec 3
        if ($response.StatusCode -eq 200) {
            $ready = $true
            break
        }
    } catch {
        Start-Sleep -Seconds 2
    }
}
if (-not $ready) {
    throw "The isolated backend readiness check failed."
}

$expectedProvider = if ($activateOpenAI) { "openai" } else { "mock" }
$settingsArgs = @("--project-name", $project, "-f", $composeFile)
if ($activateOpenAI) {
    $settingsArgs += @("-f", $openAIFile)
}
$settingsArgs += @(
    "exec", "-T", "backend", "python", "-c",
    "from app.core.config import get_settings; s=get_settings(); assert s.stripe_enabled is False; assert s.ai_provider == '$expectedProvider'; assert s.ai_global_concurrency == 1; assert s.ai_daily_token_limit == 10240; print('phase4b_runtime_configured=true')"
)
$settingsCheck = & docker compose @settingsArgs
if ($LASTEXITCODE -ne 0 -or $settingsCheck -notcontains "phase4b_runtime_configured=true") {
    throw "The isolated runtime did not confirm its security configuration."
}

if (-not $SkipFrontend) {
    if ($activateOpenAI) {
        Remove-Item Env:NEXUSAI_OPENAI_API_KEY -ErrorAction SilentlyContinue
    }
    $bun = Get-Command bun -CommandType Application -ErrorAction Stop | Select-Object -First 1
    $frontendPath = Join-Path $root "frontend"
    $env:VITE_DATA_MODE = "api"
    $env:VITE_API_BASE_URL = "/api/v1"
    $env:API_PROXY_TARGET = "http://127.0.0.1:8104"
    $frontend = Start-Process -FilePath $bun.Source -ArgumentList @(
        "run", "dev", "--", "--host", "127.0.0.1", "--port", "5174", "--strictPort"
    ) -WorkingDirectory $frontendPath -PassThru -WindowStyle Hidden
    Write-Output "Frontend process id: $($frontend.Id)"
}

$mode = if ($activateOpenAI) { "owner-approved-openai" } else { "mock-only-preparation" }
Write-Output "Phase 4B runtime mode: $mode"
Write-Output "Backend health: http://127.0.0.1:8104/health/ready"
if (-not $SkipFrontend) {
    Write-Output "Frontend URL: http://127.0.0.1:5174/"
}
