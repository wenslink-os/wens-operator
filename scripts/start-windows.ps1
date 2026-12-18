$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Push-Location $root
try {
    $python = Join-Path $root ".venv\Scripts\python.exe"
    if (-not (Test-Path $python)) { throw "Run scripts\install-windows.ps1 first." }
    & $python -m operator_core gui
    if ($LASTEXITCODE -ne 0) { throw "WENS Operator failed to start." }
} finally {
    Pop-Location
}
