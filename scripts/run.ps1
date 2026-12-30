# AEGIS local project launcher (Windows PowerShell)
# Starts the ML inference service, API gateway and web console.
# Usage:
#   .\scripts\run.ps1
#   .\scripts\run.ps1 -SkipMigrations

param(
    [switch]$SkipMigrations
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$VenvPython = Join-Path $RepoRoot "env\Scripts\python.exe"
$BackendEnv = Join-Path $RepoRoot "backend\.env"
$FrontendEnv = Join-Path $RepoRoot "frontend\.env.local"
$FrontendDir = Join-Path $RepoRoot "frontend"

if (-not (Test-Path $VenvPython)) {
    Write-Error "Missing Python at env\Scripts\python.exe. Create the environment first: uv venv env --python 3.12; uv pip install --python env\Scripts\python.exe --index-strategy unsafe-best-match -r requirements.txt"
}

if (-not (Test-Path $BackendEnv)) {
    Write-Error "Missing backend\.env. Copy backend\.env.example to backend\.env and configure it first."
}

if (-not (Test-Path $FrontendEnv)) {
    Write-Error "Missing frontend\.env.local. Copy frontend\.env.example to frontend\.env.local and configure it first."
}

$UseUv = $null -ne (Get-Command uv -ErrorAction SilentlyContinue)

function Invoke-RepoPython {
    param([Parameter(ValueFromRemainingArguments = $true)][string[]]$Arguments)
    Push-Location $RepoRoot
    try {
        if ($UseUv) {
            & uv run --no-project --python $VenvPython @Arguments
        } else {
            & $VenvPython @Arguments
        }
        if ($LASTEXITCODE -ne 0) {
            throw "Command failed with exit code $LASTEXITCODE"
        }
    } finally {
        Pop-Location
    }
}

if (-not $SkipMigrations) {
    Write-Host "Running database migrations..." -ForegroundColor Cyan
    try {
        Invoke-RepoPython scripts\migrate_database.py
    } catch {
        Write-Host ""
        Write-Host "Database migration failed." -ForegroundColor Red
        Write-Host "Check that DATABASE_URL in backend\.env points to a reachable database." -ForegroundColor Yellow
        Write-Host "For a local SQLite run, set ENVIRONMENT=development and DATABASE_URL=sqlite:///./aegis.db in backend\.env, then rerun this script." -ForegroundColor Yellow
        exit 1
    }
}

if ($UseUv) {
    $mlArgs = @("run", "--no-project", "--python", $VenvPython, "-m", "uvicorn", "src.api.app:app", "--host", "127.0.0.1", "--port", "8080")
    $apiArgs = @("run", "--no-project", "--python", $VenvPython, "-m", "uvicorn", "app.main:app", "--app-dir", "backend", "--host", "127.0.0.1", "--port", "8000", "--reload")
    $mlFile = "uv"
    $apiFile = "uv"
} else {
    $mlArgs = @("-m", "uvicorn", "src.api.app:app", "--host", "127.0.0.1", "--port", "8080")
    $apiArgs = @("-m", "uvicorn", "app.main:app", "--app-dir", "backend", "--host", "127.0.0.1", "--port", "8000", "--reload")
    $mlFile = $VenvPython
    $apiFile = $VenvPython
}

$mlProc = Start-Process -FilePath $mlFile -ArgumentList $mlArgs `
    -WorkingDirectory $RepoRoot -PassThru -NoNewWindow

$apiProc = Start-Process -FilePath $apiFile -ArgumentList $apiArgs `
    -WorkingDirectory $RepoRoot -PassThru -NoNewWindow

$webProc = Start-Process -FilePath "npm.cmd" `
    -ArgumentList "run", "dev", "--", "--port", "3000" `
    -WorkingDirectory $FrontendDir -PassThru -NoNewWindow

Write-Host ""
Write-Host "AEGIS services started:" -ForegroundColor Green
Write-Host "  ML inference service:  http://127.0.0.1:8080/health"
Write-Host "  API gateway:           http://127.0.0.1:8000/docs"
Write-Host "  Web console:           http://127.0.0.1:3000"
Write-Host "Press Ctrl+C to stop all services." -ForegroundColor Yellow

try {
    Wait-Process -Id $mlProc.Id, $apiProc.Id, $webProc.Id
} finally {
    foreach ($proc in @($mlProc, $apiProc, $webProc)) {
        if ($proc -and -not $proc.HasExited) {
            Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
        }
    }
}
