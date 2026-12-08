# HIK-AI â€” Graceful Stop Script
$RootDir = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$PidFile = Join-Path $RootDir "storage\hik_ai.pids.json"

if (Test-Path $PidFile) {
    $pids = Get-Content $PidFile | ConvertFrom-Json
    foreach ($p in @($pids.backend_pid, $pids.frontend_pid)) {
        if ($p) {
            Stop-Process -Id $p -ErrorAction SilentlyContinue
        }
    }
    Remove-Item $PidFile -ErrorAction SilentlyContinue
    Write-Host "Stopped HIK-AI processes." -ForegroundColor Green
} else {
    Write-Host "No PID file found." -ForegroundColor Yellow
}
