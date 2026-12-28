# AEGIS Round 2 - rebuild the local demo state from scratch (synthetic data only)
# Stops the demo stack, recreates .runtime\round2_demo, provisions the demo user,
# starts the three services + outbox runner and seeds the deterministic fixture.
# Usage:  powershell -ExecutionPolicy Bypass -File docs\incursion2027\round2\demo\reset_demo.ps1
$ErrorActionPreference = "Stop"
$repo = (Resolve-Path (Join-Path $PSScriptRoot "..\..\..\..")).Path
$runtime = Join-Path $repo ".runtime\round2_demo"

& (Join-Path $PSScriptRoot "stop_stack.ps1")
Start-Sleep -Seconds 2
if (Test-Path $runtime) {
    Get-ChildItem $runtime -Force | ForEach-Object { Remove-Item $_.FullName -Recurse -Force }
} else {
    New-Item -ItemType Directory -Force -Path $runtime | Out-Null
}

$demoDbUrl = "sqlite+aiosqlite:///" + ((Join-Path $runtime "aegis_demo.db") -replace '\\', '/')
$env:DATABASE_URL = $demoDbUrl
$env:AEGIS_NEW_USER_PASSWORD = "AegisDemo#Round2-2026"
$env:AEGIS_PII_MASK_SALT = "aegis-round2-demo-local-salt"
Push-Location $repo
try {
    & ".\.venv\Scripts\python.exe" "scripts\create_user.py" --email "analyst@aegis-demo.local" `
        --full-name "Demo Analyst" --org "AEGIS Demo Org (Synthetic Data)" --role ADMIN
} finally {
    Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue
    Remove-Item Env:AEGIS_NEW_USER_PASSWORD -ErrorAction SilentlyContinue
    Remove-Item Env:AEGIS_PII_MASK_SALT -ErrorAction SilentlyContinue
    Pop-Location
}

& (Join-Path $PSScriptRoot "start_stack.ps1")
if ($LASTEXITCODE -ne 0) { Write-Host "Stack failed to start"; exit 1 }

Push-Location $repo
try {
    & ".\.venv\Scripts\python.exe" "docs\incursion2027\round2\demo\seed_demo.py"
} finally {
    Pop-Location
}
