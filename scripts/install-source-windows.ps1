[CmdletBinding()]
param([string]$PythonExe)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Push-Location $root
try {
    if (-not $PythonExe) {
        if (-not (Get-Command py -ErrorAction SilentlyContinue)) {
            throw "Install standard x64 Python 3.14.11 or newer 3.14 from https://www.python.org/downloads/windows/."
        }
        $PythonExe = (& py -3.14 -c "import sys; print(sys.executable)")
        if ($LASTEXITCODE -ne 0) { throw "Python 3.14 not found." }
    }
    if (-not (Test-Path -LiteralPath $PythonExe -PathType Leaf)) { throw "Python executable not found." }
    & $PythonExe scripts/native_release_gate.py --runtime-only
    if ($LASTEXITCODE -ne 0) { throw "Runtime security baseline failed." }

    $envDir = Join-Path $root ".venv-secure"
    if (Test-Path -LiteralPath $envDir) { throw "Use a fresh extracted source directory; existing .venv-secure is not replaced." }
    & $PythonExe -m venv $envDir
    if ($LASTEXITCODE -ne 0) { throw "Virtual environment creation failed." }
    $venv = Join-Path $envDir "Scripts\python.exe"
    & $venv scripts/bootstrap-pip.py
    if ($LASTEXITCODE -ne 0) { throw "Pinned pip bootstrap failed." }
    & $venv -m pip --isolated --disable-pip-version-check install --index-url https://pypi.org/simple --only-binary=:all: --require-hashes -r requirements-windows-secure.txt
    if ($LASTEXITCODE -ne 0) { throw "Hash-pinned dependency installation failed." }
    & $venv -m pip check
    if ($LASTEXITCODE -ne 0) { throw "Dependency consistency failed." }
    & $venv scripts/native_release_gate.py --runtime-only
    if ($LASTEXITCODE -ne 0) { throw "Installed runtime verification failed." }
    & $venv -c "from PIL import Image; import pywinauto, comtypes, win32api"
    if ($LASTEXITCODE -ne 0) { throw "Windows dependency import failed." }
    & $venv -m unittest discover -s tests -q
    if ($LASTEXITCODE -ne 0) { throw "Source tests failed." }
    & $venv -m unittest discover -s tests -p smoke_dashboard.py -v
    if ($LASTEXITCODE -ne 0) { throw "Dashboard smoke failed." }
    $marker = Join-Path $envDir "wens-source-ready.txt"
    & $venv -m operator_core --version | Set-Content -LiteralPath $marker -Encoding ASCII
    if ($LASTEXITCODE -ne 0) { throw "Version check failed." }
    Write-Host "Setup complete. Run scripts\start-source-windows.ps1."
} finally { Pop-Location }
