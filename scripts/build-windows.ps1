[CmdletBinding()]
param([switch]$InternalOnly)
if (-not $InternalOnly) { throw "Frozen EXE builds are internal QA only. Use scripts/install-source-windows.ps1 for the source delivery." }
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Push-Location $root
try {
    $python = Join-Path $root ".venv\Scripts\python.exe"
    if (-not (Test-Path $python)) { throw "Run scripts/install-windows.ps1 first." }
    $version = & $python -m operator_core --version
    if ($LASTEXITCODE -ne 0 -or $version -notmatch '^\d+\.\d+\.\d+$') {
        throw "Cannot determine application version."
    }
    $versionFile = Join-Path $root ".venv\version-info.txt"
    & $python scripts/write-version-info.py $version $versionFile
    if ($LASTEXITCODE -ne 0) { throw "Version resource generation failed." }
    $buildId = (Get-Date -Format "yyyyMMdd-HHmmssfff") + "-" + [guid]::NewGuid().ToString("N").Substring(0,8)
    $setupName = "WENS-Operator-Setup-v$version-$buildId"
    $setup = Join-Path $root "dist\$setupName.exe"
    & $python -c "import importlib.metadata as m; import sys; names={d.metadata['Name'].lower() for d in m.distributions()}; sys.exit(bool(names & {'pyautogui','mouseinfo'}))"
    if ($LASTEXITCODE -ne 0) { throw "Use a clean build venv without legacy PyAutoGUI/MouseInfo packages." }
    & $python scripts/bootstrap-pip.py
    if ($LASTEXITCODE -ne 0) { throw "Build pip bootstrap failed." }
    & $python -m pip install -r requirements-desktop.txt "pyinstaller>=6.11,<7"
    if ($LASTEXITCODE -ne 0) { throw "Build dependencies failed." }
    & $python -m PyInstaller --noconfirm --clean --windowed --onedir --version-file $versionFile --name WENS-Operator --paths $root --add-data "LICENSE;." --add-data "README.md;." --collect-submodules pywinauto --collect-submodules comtypes --exclude-module pyautogui --exclude-module mouseinfo --hidden-import PIL.ImageGrab packaging/launcher.py
    if ($LASTEXITCODE -ne 0) { throw "Application build failed." }
    $app = Join-Path $root "dist\WENS-Operator\WENS-Operator.exe"
    $report = Join-Path (Split-Path -Parent $app) "self-test.txt"
    Remove-Item $report -ErrorAction SilentlyContinue
    $proc = Start-Process -FilePath $app -ArgumentList "--self-test" -PassThru
    if (-not $proc.WaitForExit(90000)) {
        Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
        throw "Frozen app smoke test timed out."
    }
    if (Test-Path $report) { Get-Content $report }
    if ($proc.ExitCode -ne 0 -or -not (Test-Path $report)) { throw "Frozen app smoke test failed." }
    if ((Get-Content $report -Raw) -notlike "PASS:*") { throw "Frozen app smoke report invalid." }
    Remove-Item $report
    & $python scripts/collect-notices.py "dist/WENS-Operator" "dist/THIRD-PARTY-NOTICES.zip"
    if ($LASTEXITCODE -ne 0) { throw "Third-party notice collection failed." }
    & $python -c "import shutil; shutil.make_archive('packaging/payload','zip','dist/WENS-Operator')"
    if ($LASTEXITCODE -ne 0) { throw "Payload packaging failed." }
    try {
        & $python -m PyInstaller --noconfirm --clean --windowed --onefile --version-file $versionFile --name $setupName --add-data "packaging/payload.zip;." packaging/installer.py
        if ($LASTEXITCODE -ne 0) { throw "Installer build failed." }
    } finally {
        Remove-Item packaging/payload.zip -ErrorAction SilentlyContinue
    }
    foreach ($binary in @($app, $setup)) {
        $info = (Get-Item -LiteralPath $binary).VersionInfo
        if ($info.ProductName -ne "WENS Operator" -or $info.ProductVersion -ne $version) {
            throw "PE product metadata validation failed."
        }
    }
    & $python scripts/collect-notices.py "dist/WENS-Operator" "dist/THIRD-PARTY-NOTICES.zip" --installer $setup
    if ($LASTEXITCODE -ne 0) { throw "Installer native inventory failed." }
    Get-FileHash -LiteralPath $setup -Algorithm SHA256
    Write-Host "Installer: $setup"
} finally {
    Pop-Location
}
