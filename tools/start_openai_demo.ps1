[CmdletBinding()]
param(
    [switch]$OwnerApproved,
    [switch]$BudgetApproved,
    [switch]$PromptForApiKey,
    [switch]$SkipFrontend
)

$ErrorActionPreference = "Stop"

if ($OwnerApproved -ne $BudgetApproved) {
    throw "OwnerApproved and BudgetApproved must be supplied together."
}

$activateOpenAI = $OwnerApproved -and $BudgetApproved
if ($PromptForApiKey -and -not $activateOpenAI) {
    throw "PromptForApiKey requires OwnerApproved and BudgetApproved."
}

$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$composeFile = Join-Path $root "compose.phase4b-demo.yaml"
$openAIFile = Join-Path $root "compose.phase4b-demo.openai.yaml"
$project = "nexusai-phase4b-demo"
$secureApiKey = $null
$apiKeyPointer = [IntPtr]::Zero

try {
    if ($activateOpenAI) {
        if ($PromptForApiKey) {
            $secureApiKey = Read-Host -Prompt "OpenAI API key (input hidden; never paste it into the command line)" -AsSecureString
            if ($null -eq $secureApiKey -or $secureApiKey.Length -eq 0) {
                throw "An OpenAI API key is required for owner-approved activation."
            }
            $apiKeyPointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secureApiKey)
            $env:NEXUSAI_OPENAI_API_KEY = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($apiKeyPointer)
        }
        if ([string]::IsNullOrWhiteSpace($env:NEXUSAI_OPENAI_API_KEY)) {
            throw "NEXUSAI_OPENAI_API_KEY must be entered with -PromptForApiKey or injected into this owner-controlled process without displaying it."
        }
    }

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
    $expectedExternal = if ($activateOpenAI) { "True" } else { "False" }
    $settingsCode = "from decimal import Decimal; from app.core.config import get_settings; s=get_settings(); assert s.stripe_enabled is False; assert s.ai_provider == '$expectedProvider'; assert s.ai_external_enabled is $expectedExternal; assert s.ai_openai_model == 'gpt-5.4-mini'; assert s.ai_global_concurrency == 1; assert s.ai_daily_token_limit == 10240; assert s.ai_daily_cost_limit_usd == Decimal('0.02'); assert s.ai_max_context_tokens == 4096; assert s.ai_max_output_tokens == 1024; assert s.ai_request_timeout_seconds == 45; assert s.ai_generation_timeout_seconds == 30; print('phase4b_runtime_configured=true')"
    $settingsArgs = @("--project-name", $project, "-f", $composeFile)
    if ($activateOpenAI) {
        $settingsArgs += @("-f", $openAIFile)
    }
    $settingsArgs += @("exec", "-T", "backend", "python", "-c", $settingsCode)
    $settingsCheck = & docker compose @settingsArgs
    if ($LASTEXITCODE -ne 0 -or $settingsCheck -notcontains "phase4b_runtime_configured=true") {
        throw "The isolated runtime did not confirm its security and budget configuration."
    }

    if ($activateOpenAI) {
        Remove-Item Env:NEXUSAI_OPENAI_API_KEY -ErrorAction SilentlyContinue
    }

    if (-not $SkipFrontend) {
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
} finally {
    if ($apiKeyPointer -ne [IntPtr]::Zero) {
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($apiKeyPointer)
    }
    if ($null -ne $secureApiKey) {
        $secureApiKey.Dispose()
    }
    if ($activateOpenAI) {
        Remove-Item Env:NEXUSAI_OPENAI_API_KEY -ErrorAction SilentlyContinue
    }
}
