# TrustMesh local runbook — API + dashboard
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

Write-Host "== TrustMesh start ==" -ForegroundColor Cyan

if (-not (Test-Path .\.venv\Scripts\python.exe)) {
  Write-Host "Creating .venv..."
  python -m venv .venv
}
& .\.venv\Scripts\python.exe -m pip install -q -r requirements.txt

if (-not (Test-Path .\.env)) {
  Write-Host "ERROR: .env missing. Copy .env.example and add DATABASE_URL + verifier keys." -ForegroundColor Red
  exit 1
}

Write-Host "Applying Neon schema..."
& .\.venv\Scripts\python.exe scripts\apply_neon_schema.py

Write-Host "Smoke..."
& .\.venv\Scripts\python.exe scripts\smoke_ready.py
if ($LASTEXITCODE -ne 0) {
  Write-Host "Smoke failed — fix before demos." -ForegroundColor Red
  exit $LASTEXITCODE
}

Write-Host "Starting API on :8080 ..."
Start-Process -NoNewWindow -FilePath ".\.venv\Scripts\python.exe" -ArgumentList "-m","uvicorn","trustmesh.main:app","--host","127.0.0.1","--port","8080"

Set-Location dashboard
if (-not (Test-Path .\node_modules)) {
  npm install
}
Write-Host "Starting dashboard (Vite) ..."
Start-Process -NoNewWindow -FilePath "npm" -ArgumentList "run","dev","--","--port","5173","--strictPort"

Start-Sleep -Seconds 3
Write-Host ""
Write-Host "API:       http://127.0.0.1:8080/health" -ForegroundColor Green
Write-Host "Dashboard: http://127.0.0.1:5173/" -ForegroundColor Green
Write-Host "Admin:     open Admin tab · Lab: open Lab tab and Run all probes" -ForegroundColor Green
Write-Host ""
Write-Host "If Neon is still claimable, run before it expires:" -ForegroundColor Yellow
Write-Host "  neon claim accept lucky-bonus-20032140"
