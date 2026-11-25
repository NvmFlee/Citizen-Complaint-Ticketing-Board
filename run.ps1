$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$projectPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $projectPython)) {
    py -3 -m venv .venv
    & $projectPython -m pip install -r requirements.txt
}
Write-Host 'Starting Citizen Complaint Board at http://127.0.0.1:5000'
& $projectPython app.py
