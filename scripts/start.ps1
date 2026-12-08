# HIK-AI â€” Start Backend & Frontend
$ErrorActionPreference = "Stop"
$RootDir = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$PyExe = Join-Path $RootDir ".venv\Scripts\python.exe"
$PidFile = Join-Path $RootDir "storage\hik_ai.pids.json"

if (!(Test-Path $PyExe)) {
    throw "Virtual environment not found. Run .\scripts\setup.ps1 first."
}

$env:YOLO_CONFIG_DIR = Join-Path $RootDir ".cache\ultralytics"
$env:TORCH_HOME = Join-Path $RootDir ".cache\torch"

Write-Host "Starting HIK-AI Backend (127.0.0.1:8000)..." -ForegroundColor Cyan
$backendProc = Start-Process -FilePath $PyExe -ArgumentList "-m uvicorn app.main:app --host 127.0.0.1 --port 8000" -WorkingDirectory (Join-Path $RootDir "backend") -PassThru -WindowStyle Minimized

Write-Host "Starting HIK-AI Frontend (127.0.0.1:5173)..." -ForegroundColor Cyan
$frontendProc = Start-Process -FilePath "npm.cmd" -ArgumentList "run dev -- --host 127.0.0.1 --port 5173" -WorkingDirectory (Join-Path $RootDir "frontend") -PassThru -WindowStyle Minimized

@{ backend_pid = $backendProc.Id; frontend_pid = $frontendProc.Id } | ConvertTo-Json | Set-Content $PidFile

Start-Sleep -Seconds 3
Start-Process "http://127.0.0.1:5173"
Write-Host "HIK-AI running! Dashboard: http://127.0.0.1:5173 | API Docs: http://127.0.0.1:8000/docs" -ForegroundColor Green
