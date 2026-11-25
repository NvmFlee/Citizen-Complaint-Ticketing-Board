$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$projectPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $projectPython)) { py -3 -m venv .venv }
& $projectPython -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }
& $projectPython scripts\fetch_assets.py
& $projectPython create_superadmin.py
if ($LASTEXITCODE -ne 0) { throw 'Super Admin setup failed. Check .env.' }
& $projectPython seed_data.py
Write-Host 'Setup complete. Run .\run.ps1 to start. Login details: private\initial-logins.md'
