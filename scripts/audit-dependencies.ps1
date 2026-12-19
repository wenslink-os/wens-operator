[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$OutputDirectory,
    [ValidateSet(".venv", ".venv-secure")][string]$Environment = ".venv"
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$site = Join-Path $root "$Environment\Lib\site-packages"
if (-not (Test-Path -LiteralPath $site -PathType Container)) { throw "Build environment missing." }
New-Item -ItemType Directory -Force $OutputDirectory | Out-Null
$output = (Resolve-Path -LiteralPath $OutputDirectory).Path
$tools = Join-Path ([System.IO.Path]::GetTempPath()) ("wens-audit-" + [guid]::NewGuid().ToString("N"))
try {
    $buildPython = Join-Path $root "$Environment\Scripts\python.exe"
    & $buildPython -m venv $tools
    if ($LASTEXITCODE -ne 0) { throw "Audit environment failed." }
    $audit = Join-Path $tools "Scripts\python.exe"
    & $audit (Join-Path $root "scripts\bootstrap-pip.py")
    if ($LASTEXITCODE -ne 0) { throw "Audit pip bootstrap failed." }
    & $audit -m pip install "pip-audit==2.10.1"
    if ($LASTEXITCODE -ne 0) { throw "Audit tool installation failed." }
    & $buildPython -m pip freeze --all | Set-Content (Join-Path $output "build-dependencies.txt") -Encoding UTF8
    if ($LASTEXITCODE -ne 0) { throw "Dependency inventory failed." }
    & $audit -m pip_audit --strict --path $site --format cyclonedx-json --output (Join-Path $output "python-build-sbom.json")
    if ($LASTEXITCODE -ne 0) { throw "Dependency audit failed or found known vulnerabilities. Review SBOM; do not publish." }
    if (-not (Test-Path (Join-Path $output "python-build-sbom.json") -PathType Leaf)) { throw "SBOM missing." }
} finally {
    if (Test-Path -LiteralPath $tools) { Remove-Item -LiteralPath $tools -Recurse -Force }
}
