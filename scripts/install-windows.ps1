[CmdletBinding()]
param([switch]$Desktop, [switch]$Voice)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Push-Location $root
try {
    $python = $null
    $pythonArgs = @()
    if (Get-Command py -ErrorAction SilentlyContinue) {
        foreach ($version in @("-3.12", "-3.11", "-3.13")) {
            try { & py $version -c "import sys" 2>$null } catch { continue }
            if ($LASTEXITCODE -eq 0) {
                $python = "py"
                $pythonArgs = @($version)
                break
            }
        }
    }
    if (-not $python) {
        if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
            throw "Install Python 3.11 or 3.12 from python.org first."
        }
        $python = "python"
        $pythonArgs = @()
    }
    & $python @pythonArgs -c "import sys; raise SystemExit(not ((3,11) <= sys.version_info[:2] <= (3,13)))"
    if ($LASTEXITCODE -ne 0) { throw "Use Python 3.11, 3.12, or 3.13." }
    if (-not (Test-Path ".venv\Scripts\python.exe")) {
        & $python @pythonArgs -m venv .venv
        if ($LASTEXITCODE -ne 0) { throw "Virtual environment creation failed." }
    }
    $venv = Join-Path $root ".venv\Scripts\python.exe"
    if ($Desktop -or $Voice) {
        & $venv scripts/bootstrap-pip.py
        if ($LASTEXITCODE -ne 0) { throw "Dependency installer bootstrap failed." }
    }
    if ($Desktop) {
        & $venv -m pip install -r requirements-desktop.txt
        if ($LASTEXITCODE -ne 0) { throw "Desktop dependency installation failed." }
    }
    if ($Voice) {
        & $venv -m pip install -r requirements-voice.txt
        if ($LASTEXITCODE -ne 0) { throw "Voice dependency installation failed." }
    }
    & $venv -m unittest discover -s tests -v
    if ($LASTEXITCODE -ne 0) { throw "Core tests failed." }
    & $venv -m operator_core --version
    Write-Host "Setup complete. Launch: .\.venv\Scripts\python.exe -m operator_core gui"
    if ($Desktop) { Write-Host "Desktop OCR also requires local Tesseract and language data." }
    if ($Voice) { Write-Host "Voice needs an extracted local Vosk model directory." }
} finally {
    Pop-Location
}
