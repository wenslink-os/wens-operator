[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$Installer,
    [Parameter(Mandatory=$true)][string]$ChecksumFile,
    [string]$SignerThumbprint,
    [switch]$AllowUnsigned,
    [switch]$VerifyProvenance
)
$ErrorActionPreference = "Stop"
if (-not (Test-Path -LiteralPath $Installer -PathType Leaf) -or
    -not (Test-Path -LiteralPath $ChecksumFile -PathType Leaf)) { throw "Verification inputs missing." }
$asset = Get-Item -LiteralPath $Installer
$entries = @()
foreach ($line in Get-Content -LiteralPath $ChecksumFile) {
    if ($line -match '^([a-fA-F0-9]{64})\s+\*?(.+)$' -and $Matches[2] -ceq $asset.Name) {
        $entries += $Matches[1]
    }
}
if ($entries.Count -ne 1) { throw "Expected exactly one checksum for this installer." }
$actual = (Get-FileHash -LiteralPath $asset.FullName -Algorithm SHA256).Hash
if ($actual -ne $entries[0]) { throw "Checksum mismatch." }
$signature = Get-AuthenticodeSignature -LiteralPath $asset.FullName
if ($signature.Status -eq "Valid") {
    if (-not $SignerThumbprint -or $signature.SignerCertificate.Thumbprint -ne ($SignerThumbprint -replace '\s','')) {
        throw "Valid signature but expected publisher certificate thumbprint not confirmed."
    }
} elseif (-not $AllowUnsigned -or $signature.Status -ne "NotSigned") {
    throw "Signature is not valid: $($signature.Status)"
}
if ($VerifyProvenance) {
    gh attestation verify $asset.FullName --repo wenslink-os/wens-operator
    if ($LASTEXITCODE -ne 0) { throw "Artifact provenance verification failed." }
}
[pscustomobject]@{
    Installer = $asset.Name
    SHA256 = $actual
    SignatureStatus = [string]$signature.Status
    Signer = if ($signature.SignerCertificate) { $signature.SignerCertificate.Subject } else { $null }
    ProvenanceVerified = [bool]$VerifyProvenance
}
