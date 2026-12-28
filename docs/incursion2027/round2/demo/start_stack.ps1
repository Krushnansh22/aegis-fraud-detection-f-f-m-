# AEGIS Round 2 - start the local demo stack (ML inference :8080, API :8000, web :3000, outbox runner)
# Usage:  powershell -ExecutionPolicy Bypass -File docs\incursion2027\round2\demo\start_stack.ps1
$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "demo_env.ps1")
$log = Join-Path $DemoRuntime "logs"
New-Item -ItemType Directory -Force -Path $log | Out-Null

function Test-Port([int]$port) {
    return [bool](Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue)
}

$venvPy = Join-Path $RepoRoot ".venv\Scripts\python.exe"
$apiDir = Join-Path $RepoRoot "apps\api"
$webStandalone = Join-Path $RepoRoot "apps\web\.next\standalone"

if (-not (Test-Port 8080)) {
    Write-Host "Starting ML inference service on :8080 ..."
    Start-Process -FilePath $venvPy -ArgumentList "-m","uvicorn","src.api.app:app","--host","127.0.0.1","--port","8080" `
        -WorkingDirectory $RepoRoot -RedirectStandardOutput "$log\ml.out.log" -RedirectStandardError "$log\ml.err.log" -WindowStyle Hidden
} else { Write-Host "ML service already listening on :8080" }

if (-not (Test-Port 8000)) {
    Write-Host "Starting API gateway on :8000 (demo SQLite profile) ..."
    Start-Process -FilePath $venvPy -ArgumentList "-m","uvicorn","app.main:app","--host","127.0.0.1","--port","8000" `
        -WorkingDirectory $apiDir -RedirectStandardOutput "$log\api.out.log" -RedirectStandardError "$log\api.err.log" -WindowStyle Hidden
} else { Write-Host "API already listening on :8000" }

if (-not (Test-Port 3000)) {
    Write-Host "Starting Next.js standalone console on :3000 ..."
    $env:HOSTNAME = "127.0.0.1"; $env:PORT = "3000"; $env:NODE_ENV = "production"
    Start-Process -FilePath "node" -ArgumentList "`"$webStandalone\server.js`"" -WorkingDirectory $webStandalone `
        -RedirectStandardOutput "$log\web.out.log" -RedirectStandardError "$log\web.err.log" -WindowStyle Hidden
} else { Write-Host "Web console already listening on :3000" }

$runner = Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -like "*outbox_runner.py*" }
if (-not $runner) {
    Write-Host "Starting local outbox consumer runner ..."
    Start-Process -FilePath $venvPy -ArgumentList "`"$PSScriptRoot\outbox_runner.py`"" -WorkingDirectory $RepoRoot `
        -RedirectStandardOutput "$log\outbox.out.log" -RedirectStandardError "$log\outbox.err.log" -WindowStyle Hidden
} else { Write-Host "Outbox runner already running (pid $($runner.ProcessId -join ','))" }

Write-Host "Waiting for health ..."
$deadline = (Get-Date).AddSeconds(90)
do {
    Start-Sleep -Milliseconds 1500
    $ml = $false; $api = $false; $web = $false
    try { $ml = (Invoke-WebRequest "http://127.0.0.1:8080/health" -UseBasicParsing -TimeoutSec 3).StatusCode -eq 200 } catch {}
    try { $api = (Invoke-WebRequest "http://127.0.0.1:8000/health" -UseBasicParsing -TimeoutSec 3).StatusCode -eq 200 } catch {}
    try { $web = (Invoke-WebRequest "http://127.0.0.1:3000/login" -UseBasicParsing -TimeoutSec 3).StatusCode -eq 200 } catch {}
} until (($ml -and $api -and $web) -or (Get-Date) -gt $deadline)
Write-Host "ML=$ml API=$api WEB=$web"
if (-not ($ml -and $api -and $web)) { Write-Host "One or more services failed to start; see $log"; exit 1 }

$ready = $null
try { $ready = (Invoke-WebRequest "http://127.0.0.1:8000/health/ready" -UseBasicParsing -TimeoutSec 10).Content } catch { $ready = $_.Exception.Message }
Write-Host "API /health/ready: $ready"
