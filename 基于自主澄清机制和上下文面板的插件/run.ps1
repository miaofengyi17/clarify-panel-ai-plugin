$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if (-not (Test-Path ".venv")) {
    Write-Host "提示：建议先创建虚拟环境：python -m venv .venv; .\.venv\Scripts\Activate.ps1" -ForegroundColor Yellow
}

python -m clarify_panel @args
