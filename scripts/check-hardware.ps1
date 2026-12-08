# HIK-AI â€” Hardware & Prerequisites Check
$ErrorActionPreference = "Continue"
Write-Host "=== HIK-AI Hardware & Environment Check ===" -ForegroundColor Cyan

Get-CimInstance Win32_OperatingSystem | Select-Object Caption, Version, OSArchitecture, @{N="TotalRAM_GB";E={[math]::Round($_.TotalVisibleMemorySize/1MB,2)}}, @{N="FreeRAM_GB";E={[math]::Round($_.FreePhysicalMemory/1MB,2)}} | Format-List
Get-CimInstance Win32_Processor | Select-Object Name, NumberOfCores, NumberOfLogicalProcessors, MaxClockSpeed | Format-List
Get-CimInstance Win32_VideoController | Select-Object Name, DriverVersion | Format-List
Get-PSDrive -PSProvider FileSystem | Select-Object Name, @{N="FreeGB";E={[math]::Round($_.Free/1GB,2)}} | Format-Table

Write-Host "Python 3.12:" (py -3.12 --version 2>&1)
Write-Host "Node.js:" (node --version 2>&1)
Write-Host "npm:" (npm --version 2>&1)
Write-Host "Git:" (git --version 2>&1)

$venvPython = Join-Path $PSScriptRoot "..\.venv\Scripts\python.exe"
if (Test-Path $venvPython) {
    Write-Host "`nChecking OpenVINO / PyTorch devices in .venv..." -ForegroundColor Green
    & $venvPython -c "import sys; sys.path.insert(0, 'backend'); from app.inference.engine import detect_available_devices; import json; print(json.dumps(detect_available_devices(), indent=2))"
} else {
    Write-Host "`n.venv not yet initialized. Run .\scripts\setup.ps1 first." -ForegroundColor Yellow
}
