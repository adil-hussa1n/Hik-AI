# HIK-AI â€” Database & Config Backup
$RootDir = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$PyExe = Join-Path $RootDir ".venv\Scripts\python.exe"

Push-Location (Join-Path $RootDir "backend")
& $PyExe -c "from app.database.init_db import backup_sqlite_database; p = backup_sqlite_database(); print('Backup created at:', p)"
Pop-Location
