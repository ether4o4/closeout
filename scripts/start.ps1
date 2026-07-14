# CLOSEOUT local development on Windows (PowerShell).
# Runs the FastAPI worker (SQLite) and the Next.js web dev server.
$ErrorActionPreference = "Stop"

$Root   = Split-Path -Parent $PSScriptRoot
$Worker = Join-Path $Root "services\worker"
$Web    = Join-Path $Root "apps\web"

if (-not $env:CLOSEOUT_SECRET_KEY) { $env:CLOSEOUT_SECRET_KEY = "dev-insecure-secret-key-change-me" }
if (-not $env:CLOSEOUT_DATA_DIR)   { $env:CLOSEOUT_DATA_DIR   = (Join-Path $Root ".closeout-data") }
if (-not $env:CLOSEOUT_DATABASE_URL) {
    $env:CLOSEOUT_DATABASE_URL = "sqlite:///" + (Join-Path $env:CLOSEOUT_DATA_DIR "closeout.db")
}
if (-not $env:BACKEND_URL) { $env:BACKEND_URL = "http://localhost:8000" }

New-Item -ItemType Directory -Force -Path $env:CLOSEOUT_DATA_DIR | Out-Null

Write-Host "==> CLOSEOUT dev (Windows)" -ForegroundColor Cyan

# --- worker ---
Set-Location $Worker
if (-not (Test-Path ".venv")) {
    Write-Host "==> creating Python venv + installing deps"
    python -m venv .venv
    & ".venv\Scripts\python.exe" -m pip install --upgrade pip -q
    & ".venv\Scripts\pip.exe" install -r requirements.txt -q
}
& ".venv\Scripts\alembic.exe" upgrade head
$workerProc = Start-Process -PassThru -NoNewWindow ".venv\Scripts\uvicorn.exe" `
    -ArgumentList "app.main:app","--host","0.0.0.0","--port","8000"

# --- web ---
Set-Location $Web
if (-not (Test-Path "node_modules")) {
    Write-Host "==> installing web deps"
    npm install
}
$webProc = Start-Process -PassThru -NoNewWindow "npm" -ArgumentList "run","dev"

Write-Host ""
Write-Host "  CLOSEOUT is starting:" -ForegroundColor Green
Write-Host "    Web:  http://localhost:3000"
Write-Host "    API:  http://localhost:8000/api/health"
Write-Host ""
Write-Host "Press Ctrl+C to stop."

try {
    Wait-Process -Id $workerProc.Id, $webProc.Id
} finally {
    Stop-Process -Id $workerProc.Id, $webProc.Id -ErrorAction SilentlyContinue
}
