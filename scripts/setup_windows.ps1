# AEGIS full project setup for Windows (PowerShell)
# Creates the UV environment, installs dependencies, prepares env files,
# runs migrations, downloads and verifies datasets, trains models and creates an admin user.
#
# Usage:
#   .\scripts\setup_windows.ps1
#   .\scripts\setup_windows.ps1 -SkipData
#   .\scripts\setup_windows.ps1 -SkipData -SkipTraining

param(
    [switch]$SkipData,
    [switch]$SkipTraining,
    [switch]$SkipFrontend,
    [switch]$SkipMigrations,
    [switch]$SkipRegistryModels,
    [string]$AdminEmail = "admin@aegis.local",
    [string]$AdminPassword = "adminaegis1234",
    [string]$AdminName = "Lead Investigator",
    [string]$AdminOrg = "Financial Intelligence Unit"
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$VenvPython = Join-Path $RepoRoot "env\Scripts\python.exe"
$VenvDir = Join-Path $RepoRoot "env"
$UseUv = $null -ne (Get-Command uv -ErrorAction SilentlyContinue)

function Write-Step([string]$Message) {
    Write-Host "`n==> $Message" -ForegroundColor Cyan
}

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
            throw "Command failed with exit code ${LASTEXITCODE}: $($Arguments -join ' ')"
        }
    } finally {
        Pop-Location
    }
}

if (-not (Test-Path $RepoRoot)) {
    Write-Error "Repository root not found."
}

Write-Step "Preparing Python environment"
if (-not (Test-Path $VenvPython)) {
    if (-not $UseUv) {
        Write-Error "uv is required to create the environment. Install uv, or create env\Scripts\python.exe with Python 3.12 first."
    }
    Push-Location $RepoRoot
    try {
        & uv venv $VenvDir --python 3.12
        if ($LASTEXITCODE -ne 0) { throw "uv venv failed" }
    } finally {
        Pop-Location
    }
}

Write-Step "Installing Python dependencies"
Push-Location $RepoRoot
try {
    if ($UseUv) {
        & uv pip install --python $VenvPython --index-strategy unsafe-best-match -r requirements.txt
    } else {
        & $VenvPython -m pip install --disable-pip-version-check -r requirements.txt
    }
    if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed" }
} finally {
    Pop-Location
}

Write-Step "Preparing environment files"
$BackendEnv = Join-Path $RepoRoot "backend\.env"
$FrontendEnv = Join-Path $RepoRoot "frontend\.env.local"
if (-not (Test-Path $BackendEnv)) {
    function New-RandomHex([int]$ByteCount) {
        $buffer = New-Object byte[] $ByteCount
        [System.Security.Cryptography.RandomNumberGenerator]::Fill($buffer)
        return (($buffer | ForEach-Object { $_.ToString("x2") }) -join "")
    }

    $envLines = Get-Content (Join-Path $RepoRoot "backend\.env.example")
    $localOverrides = @{
        ENVIRONMENT = "development"
        DEBUG = "false"
        SECRET_KEY = (New-RandomHex 32)
        AEGIS_PII_MASK_SALT = (New-RandomHex 16)
        ALLOWED_ORIGINS = "http://localhost:3000,http://127.0.0.1:3000"
        DATABASE_URL = "sqlite:///./aegis.db"
    }
    $envLines = foreach ($line in $envLines) {
        if ($line -match '^([A-Za-z_][A-Za-z0-9_]*)=(.*)$' -and $localOverrides.ContainsKey($Matches[1])) {
            "$($Matches[1])=$($localOverrides[$Matches[1]])"
        } else {
            $line
        }
    }
    [IO.File]::WriteAllLines($BackendEnv, [string[]]$envLines, (New-Object System.Text.UTF8Encoding($false)))
    Write-Host "Created backend\.env for local development (SQLite, generated secrets, localhost origins)."
    Write-Host "Edit backend\.env later to point DATABASE_URL at Supabase/PostgreSQL for production." -ForegroundColor DarkGray
} else {
    Write-Host "backend\.env already exists; leaving it unchanged"
}
if (-not (Test-Path $FrontendEnv)) {
    Copy-Item (Join-Path $RepoRoot "frontend\.env.example") $FrontendEnv
    Write-Host "Created frontend\.env.local from frontend\.env.example"
} else {
    Write-Host "frontend\.env.local already exists; leaving it unchanged"
}

if (-not $SkipFrontend) {
    Write-Step "Installing frontend dependencies"
    Push-Location (Join-Path $RepoRoot "frontend")
    try {
        & npm ci
        if ($LASTEXITCODE -ne 0) { throw "npm ci failed" }
    } finally {
        Pop-Location
    }
}

if (-not $SkipMigrations) {
    Write-Step "Running database migrations"
    Invoke-RepoPython scripts\migrate_database.py
}

Write-Step "Creating or confirming administrator"
$PreviousAdminPassword = $env:AEGIS_NEW_USER_PASSWORD
$env:AEGIS_NEW_USER_PASSWORD = $AdminPassword
try {
    Push-Location $RepoRoot
    try {
        & $VenvPython scripts\create_user.py --email $AdminEmail --full-name $AdminName --org $AdminOrg --role ADMIN
        $CreateUserExit = $LASTEXITCODE
    } finally {
        Pop-Location
    }
    if ($CreateUserExit -ne 0) {
        Write-Host "Administrator already exists or could not be created; continuing." -ForegroundColor Yellow
    }
} finally {
    if ($null -eq $PreviousAdminPassword) {
        Remove-Item Env:AEGIS_NEW_USER_PASSWORD -ErrorAction SilentlyContinue
    } else {
        $env:AEGIS_NEW_USER_PASSWORD = $PreviousAdminPassword
    }
}

$DatasetsTrained = $false
if (-not $SkipData) {
    Write-Step "Downloading and verifying datasets"
    $HasKaggle = ($env:KAGGLE_USERNAME -and $env:KAGGLE_KEY) -or $env:KAGGLE_API_TOKEN -or
        (Test-Path (Join-Path $HOME ".kaggle\kaggle.json")) -or
        (Test-Path (Join-Path $RepoRoot "kaggle.json"))

    if (-not $HasKaggle) {
        Write-Host "Kaggle credentials not found (KAGGLE_USERNAME/KAGGLE_KEY, KAGGLE_API_TOKEN, or kaggle.json)." -ForegroundColor Yellow
        Write-Host "Skipping dataset download and per-dataset training. Set credentials and rerun without -SkipData." -ForegroundColor Yellow
    } else {
        try {
            Invoke-RepoPython scripts\download_data.py
            Invoke-RepoPython scripts\verify_data.py
            if (-not $SkipTraining) {
                Write-Step "Training dataset models"
                $DatasetConfigs = @{
                    baf = "configs\baf.yaml"
                    ieee_cis = "configs\ieee_cis.yaml"
                    paysim = "configs\paysim.yaml"
                    ibm_aml = "configs\ibm_aml.yaml"
                    elliptic = "configs\elliptic.yaml"
                }
                foreach ($Dataset in $DatasetConfigs.Keys) {
                    Invoke-RepoPython -m src.train --dataset $Dataset --model all --config ($DatasetConfigs[$Dataset])
                }
                $DatasetsTrained = $true
            }
        } catch {
            Write-Host "Dataset download, verification or training failed: $($_.Exception.Message)" -ForegroundColor Yellow
            Write-Host "Continuing with registry-packaged model training." -ForegroundColor Yellow
        }
    }
}

if (-not $SkipTraining -and -not $SkipRegistryModels) {
    Write-Step "Training registry-packaged models"
    Invoke-RepoPython scripts\train_models.py --synthetic-seed 7 --dataset-name synthetic_seed_v1
    Invoke-RepoPython scripts\run_intelligence_v2_benchmark.py
    Invoke-RepoPython scripts\train_gnn.py --seed 202609 --epochs 60
    Invoke-RepoPython scripts\reproduce_transformer_training.py
    Invoke-RepoPython scripts\retrain_models.py --force
    Invoke-RepoPython scripts\build_model_registry.py
}

if ($DatasetsTrained) {
    Write-Step "Validating trained dataset models"
    Invoke-RepoPython scripts\validate_models_v3.py --datasets baf ibm_aml ieee_cis paysim
}

Write-Host "`nSetup complete." -ForegroundColor Green
Write-Host "Run the project with: .\scripts\run.ps1" -ForegroundColor Green
Write-Host "Run with Docker Compose: .\scripts\run.ps1 -Docker" -ForegroundColor Green
