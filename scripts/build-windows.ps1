[CmdletBinding()]
param()
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Push-Location $root
try {
    $python = Join-Path $root ".venv\Scripts\python.exe"
    if (-not (Test-Path $python)) { throw "Run scripts/install-windows.ps1 first." }
    & $python -m pip install -r requirements-desktop.txt "pyinstaller>=6.11,<7"
    if ($LASTEXITCODE -ne 0) { throw "Build dependencies failed." }
    & $python -m PyInstaller --noconfirm --clean --windowed --onedir --name WENS-Operator --paths $root --add-data "LICENSE;." --add-data "README.md;." --collect-submodules pywinauto --collect-submodules comtypes --hidden-import pyautogui --hidden-import PIL.ImageGrab packaging/launcher.py
    if ($LASTEXITCODE -ne 0) { throw "Application build failed." }
    $app = Join-Path $root "dist\WENS-Operator\WENS-Operator.exe"
    $proc = Start-Process -FilePath $app -ArgumentList "--self-test" -PassThru -Wait
    if ($proc.ExitCode -ne 0) { throw "Frozen app smoke test failed." }
    & $python -c "import shutil; shutil.make_archive('packaging/payload','zip','dist/WENS-Operator')"
    if ($LASTEXITCODE -ne 0) { throw "Payload packaging failed." }
    try {
        & $python -m PyInstaller --noconfirm --clean --windowed --onefile --name WENS-Operator-Setup --add-data "packaging/payload.zip;." packaging/installer.py
        if ($LASTEXITCODE -ne 0) { throw "Installer build failed." }
    } finally {
        Remove-Item packaging/payload.zip -ErrorAction SilentlyContinue
    }
    Get-FileHash "dist\WENS-Operator-Setup.exe" -Algorithm SHA256
    Write-Host "Installer: dist\WENS-Operator-Setup.exe"
} finally {
    Pop-Location
}
