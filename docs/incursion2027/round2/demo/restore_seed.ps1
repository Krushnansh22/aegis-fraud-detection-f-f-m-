# AEGIS Round 2 - restore the deterministic seeded demo state (for recording retakes).
# Stops only the API gateway + outbox runner, restores the seeded SQLite snapshot,
# clears audit anchors written after the snapshot, then restarts both processes.
# Web (:3000) and ML inference (:8080) keep running.
# Usage:  powershell -ExecutionPolicy Bypass -File docs\incursion2027\round2\demo\restore_seed.ps1
$ErrorActionPreference = "Stop"
$repo = (Resolve-Path (Join-Path $PSScriptRoot "..\..\..\..")).Path
$runtime = Join-Path $repo ".runtime\round2_demo"
$snap = Join-Path $runtime "seed_snapshot\aegis_demo_seeded.db"
if (-not (Test-Path $snap)) { Write-Host "Missing snapshot $snap - run snapshot_seed.py first"; exit 1 }

# stop API on :8000
$c = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
if ($c) {
    $p = Get-Process -Id $c.OwningProcess -ErrorAction SilentlyContinue
    if ($p -and $p.ProcessName -in @("python", "cmd")) { taskkill /PID $p.Id /T /F | Out-Null; Write-Host "Stopped API pid $($p.Id)" }
}
# stop outbox runner
Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -like "*outbox_runner.py*" } | ForEach-Object {
    taskkill /PID $_.ProcessId /T /F | Out-Null
}
Start-Sleep -Seconds 2

Remove-Item "$runtime\aegis_demo.db*" -Force -ErrorAction SilentlyContinue
Copy-Item $snap "$runtime\aegis_demo.db" -Force
Remove-Item (Join-Path $runtime "audit_anchors") -Recurse -Force -ErrorAction SilentlyContinue
# keep the runner log but truncate it per attempt
Set-Content -Path (Join-Path $runtime "outbox_runner.log") -Value "" -Encoding UTF8

& (Join-Path $PSScriptRoot "start_stack.ps1")
