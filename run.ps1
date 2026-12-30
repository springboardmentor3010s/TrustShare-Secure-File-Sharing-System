$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
if (-not (Test-Path backend/.env) -or -not (Test-Path backend/.venv/Scripts/python.exe) -or -not (Test-Path frontend/node_modules)) { throw 'Run SETUP.bat first.' }
foreach ($port in 8001,5173) {
 if (Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue) { throw "Port $port is already in use. Close your earlier TrustShare terminal windows and try again." }
}
Start-Process powershell.exe -WorkingDirectory "$PSScriptRoot/backend" -ArgumentList '-NoExit','-Command','& .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8001'
Start-Process powershell.exe -WorkingDirectory "$PSScriptRoot/frontend" -ArgumentList '-NoExit','-Command','& npm.cmd run dev'
Write-Host 'Backend: http://127.0.0.1:8001/docs'
Write-Host 'Frontend: http://127.0.0.1:5173/'
Write-Host 'Wait until both server windows are ready, then open the frontend.'
