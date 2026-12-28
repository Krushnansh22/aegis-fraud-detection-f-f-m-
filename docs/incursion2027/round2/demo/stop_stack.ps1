# AEGIS Round 2 - stop the local demo stack processes started by start_stack.ps1
$ErrorActionPreference = "SilentlyContinue"
foreach ($port in 8000, 3000, 8080) {
    $c = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($c) {
        $proc = Get-Process -Id $c.OwningProcess -ErrorAction SilentlyContinue
        if ($proc -and ($proc.ProcessName -in @("python", "node", "cmd"))) {
            Write-Host "Stopping $($proc.ProcessName) pid $($proc.Id) on :$port"
            taskkill /PID $proc.Id /T /F | Out-Null
        }
    }
}
Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -like "*outbox_runner.py*" } | ForEach-Object {
    Write-Host "Stopping outbox runner pid $($_.ProcessId)"
    taskkill /PID $_.ProcessId /T /F | Out-Null
}
Write-Host "Stopped."
