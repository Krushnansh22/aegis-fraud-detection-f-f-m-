# AEGIS project launcher (Windows PowerShell)
# Runs the whole stack with Docker Compose, or starts the ML inference service,
# API gateway and web console locally as separate processes.
#
# Usage:
#   .\scripts\run.ps1              # local: migrations + ML inference + gateway + console
#   .\scripts\run.ps1 -Docker      # containerized: docker compose up -d --build
#   .\scripts\run.ps1 -SkipMigrations

param(
    [switch]$Docker,
    [switch]$SkipMigrations
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$VenvPython = Join-Path $RepoRoot "env\Scripts\python.exe"
$BackendEnv = Join-Path $RepoRoot "backend\.env"
$FrontendEnv = Join-Path $RepoRoot "frontend\.env.local"
$FrontendDir = Join-Path $RepoRoot "frontend"

if (-not (Test-Path $BackendEnv)) {
    Write-Error "Missing backend\.env. Copy backend\.env.example to backend\.env and configure it first."
}

if (-not (Test-Path $FrontendEnv)) {
    Write-Error "Missing frontend\.env.local. Copy frontend\.env.example to frontend\.env.local and configure it first."
}

if ($Docker) {
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
        Write-Error "Docker is required for -Docker mode. Install Docker Desktop and retry."
    }
    if (-not (Test-Path (Join-Path $RepoRoot ".env"))) {
        Copy-Item (Join-Path $RepoRoot "deploy\.env.example") (Join-Path $RepoRoot ".env")
        Write-Error "Created .env from deploy\.env.example. Set DOMAIN, NEXT_PUBLIC_API_URL, ALLOWED_ORIGINS, SECRET_KEY, AEGIS_PII_MASK_SALT, DB_PASSWORD and DATABASE_URL, then rerun."
    }
    Write-Host "Building and starting the full AEGIS stack with Docker Compose..." -ForegroundColor Cyan
    Push-Location $RepoRoot
    try {
        & docker compose up -d --build
        if ($LASTEXITCODE -ne 0) {
            throw "docker compose failed with exit code $LASTEXITCODE"
        }
    } finally {
        Pop-Location
    }
    Write-Host ""
    Write-Host "AEGIS is starting in containers:" -ForegroundColor Green
    Write-Host "  Web console:           http://127.0.0.1:3000"
    Write-Host "  API gateway:           http://127.0.0.1:8000/docs"
    Write-Host "Migrations and the initial admin are handled automatically by the API container." -ForegroundColor DarkGray
    Write-Host "View logs: docker compose logs -f" -ForegroundColor Yellow
    Write-Host "Stop:      docker compose down" -ForegroundColor Yellow
    exit 0
}

if (-not (Test-Path $VenvPython)) {
    Write-Error "Missing Python at env\Scripts\python.exe. Run .\scripts\setup_windows.ps1 first, or create the environment with: uv venv env --python 3.12; uv pip install --python env\Scripts\python.exe --index-strategy unsafe-best-match -r requirements.txt"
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
