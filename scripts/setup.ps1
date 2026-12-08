# HIK-AI â€” Windows Setup Script (keeps caches & venv on workspace drive)
$ErrorActionPreference = "Stop"
$RootDir = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $RootDir

Write-Host "=== HIK-AI Setup ($RootDir) ===" -ForegroundColor Cyan

# Keep caches on workspace drive to avoid filling C:
$env:PIP_CACHE_DIR = Join-Path $RootDir ".cache\pip"
$env:npm_config_cache = Join-Path $RootDir ".cache\npm"
$env:YOLO_CONFIG_DIR = Join-Path $RootDir ".cache\ultralytics"
$env:TORCH_HOME = Join-Path $RootDir ".cache\torch"
New-Item -ItemType Directory -Force -Path $env:PIP_CACHE_DIR, $env:npm_config_cache, $env:YOLO_CONFIG_DIR, $env:TORCH_HOME | Out-Null

# 1. Verify Python 3.12 & Node
py -3.12 --version | Out-Null
node --version | Out-Null

# 2. Create .env if missing
if (!(Test-Path (Join-Path $RootDir ".env"))) {
    Copy-Item (Join-Path $RootDir ".env.example") (Join-Path $RootDir ".env")
    $secret = py -3.12 -c "import secrets; print(secrets.token_urlsafe(48))"
    (Get-Content (Join-Path $RootDir ".env")) -replace 'CHANGE_ME_TO_A_RANDOM_64_CHAR_SECRET', $secret | Set-Content (Join-Path $RootDir ".env")
    Write-Host "Generated .env with fresh local JWT secret." -ForegroundColor Green
}

# 3. Create Python venv
$VenvDir = Join-Path $RootDir ".venv"
if (!(Test-Path $VenvDir)) {
    Write-Host "Creating Python 3.12 virtual environment..." -ForegroundColor Yellow
    py -3.12 -m venv $VenvDir
}
$PyExe = Join-Path $VenvDir "Scripts\python.exe"
$PipExe = Join-Path $VenvDir "Scripts\pip.exe"

& $PyExe -m pip install --upgrade pip
& $PipExe install torch torchvision --index-url https://download.pytorch.org/whl/cpu
& $PipExe install -r (Join-Path $RootDir "backend\requirements.txt")

# 4. Install frontend dependencies
Push-Location (Join-Path $RootDir "frontend")
npm install
Pop-Location

# 5. Initialize SQLite database & export default YOLO26s OpenVINO candidate
Push-Location (Join-Path $RootDir "backend")
& $PyExe -c "import asyncio; from app.database.init_db import init_db; asyncio.run(init_db()); print('Database initialized.')"
Pop-Location

Write-Host "Downloading & exporting baseline YOLO26s OpenVINO model..." -ForegroundColor Yellow
& $PyExe (Join-Path $RootDir "ai\exporters\export_models.py") --model yolo26s --backend openvino --imgsz 640

Write-Host "`nSetup complete! Run .\scripts\start.ps1 to launch HIK-AI." -ForegroundColor Green
