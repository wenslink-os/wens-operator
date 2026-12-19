$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Push-Location $root
try {
    $python = Join-Path $root ".venv-secure\Scripts\python.exe"
    $marker = Join-Path $root ".venv-secure\wens-source-ready.txt"
    if (-not (Test-Path -LiteralPath $python -PathType Leaf) -or -not (Test-Path -LiteralPath $marker -PathType Leaf)) {
        throw "Run scripts\install-source-windows.ps1 successfully first."
    }
    & $python scripts/native_release_gate.py --runtime-only
    if ($LASTEXITCODE -ne 0) { throw "Runtime security baseline failed." }
    $version = & $python -m operator_core --version
    if ($LASTEXITCODE -ne 0 -or $version -ne (Get-Content -LiteralPath $marker -Raw).Trim()) { throw "Source version changed; reinstall in a fresh folder." }
    & $python -m operator_core gui
    if ($LASTEXITCODE -ne 0) { throw "Dashboard failed." }
} finally { Pop-Location }
