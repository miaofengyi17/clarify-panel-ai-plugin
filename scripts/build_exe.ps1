# Build a single-file Windows executable.
# Usage:  .\scripts\build_exe.ps1

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not (Get-Command pyinstaller -ErrorAction SilentlyContinue)) {
    Write-Host "PyInstaller is not installed. Run: pip install -r requirements-dev.txt" -ForegroundColor Red
    exit 1
}

pyinstaller `
    --noconfirm `
    --clean `
    --windowed `
    --onefile `
    --name ClarifyPanel `
    --icon "assets/icon.ico" `
    --add-data "clarify_panel/assets;clarify_panel/assets" `
    --collect-all customtkinter `
    --collect-submodules uvicorn `
    --hidden-import "PIL._tkinter_finder" `
    --hidden-import "uvicorn.logging" `
    --hidden-import "uvicorn.loops.auto" `
    --hidden-import "uvicorn.protocols.http.auto" `
    --hidden-import "uvicorn.protocols.websockets.auto" `
    "run.py"

Write-Host ""
Write-Host "Built: $root\dist\ClarifyPanel.exe" -ForegroundColor Green
Write-Host "Config: $HOME\.clarify_panel\config.json" -ForegroundColor DarkGray
