$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
 if (-not (Get-Command py -ErrorAction SilentlyContinue)) { throw 'Install Python 3.11 first.' }
}
if (-not (Get-Command npm.cmd -ErrorAction SilentlyContinue)) { throw 'Install Node.js LTS first.' }
if (-not (Test-Path backend/.venv/Scripts/python.exe)) {
 if (Get-Command py -ErrorAction SilentlyContinue) {
  & py -3.11 -m venv backend/.venv
  if ($LASTEXITCODE -ne 0) { & python -m venv backend/.venv }
 } else { & python -m venv backend/.venv }
 if ($LASTEXITCODE -ne 0) { throw 'Python virtual environment creation failed.' }
}
& "$PSScriptRoot/backend/.venv/Scripts/python.exe" -m pip install -r backend/requirements.txt
if ($LASTEXITCODE -ne 0) { throw 'Python dependency installation failed.' }
Push-Location frontend
try {
 & npm.cmd ci
 if ($LASTEXITCODE -ne 0) { throw 'Frontend dependency installation failed.' }
} finally { Pop-Location }
New-Item -ItemType Directory -Force backend/uploads | Out-Null
if (-not (Test-Path backend/.env)) {
 $secret = & "$PSScriptRoot/backend/.venv/Scripts/python.exe" -c "import secrets; print(secrets.token_urlsafe(48))"
 (Get-Content backend/.env.example) -replace 'REPLACE_WITH_RANDOM_SECRET', $secret | Set-Content -Encoding ASCII backend/.env
}
Write-Host 'Setup complete. Double-click START.bat or run run.ps1.' -ForegroundColor Green
