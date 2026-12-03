# Build an unsigned WiX v5 MSI from a staged Saint Martin ANP Windows tree.
# Requires: Windows, WiX Toolset v5 (`wix` on PATH) + WixToolset.UI.wixext,
#           and a staged payload directory (from build-windows.ps1).
#
# Usage:
#   .\packaging\build-windows-msi.ps1 -StageRoot <path> [-Version <ver>] [-OutDir <dist>]
#
param(
    [Parameter(Mandatory = $true)]
    [string]$StageRoot,

    [string]$Version = "",

    [string]$OutDir = ""
)

$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$Root = Resolve-Path (Join-Path $ScriptDir "..")
$WixDir = Join-Path $ScriptDir "windows"

function Get-SmanpVersion {
    $pyproject = Join-Path $Root "pyproject.toml"
    $text = Get-Content -Raw $pyproject
    if ($text -match 'version\s*=\s*"([^"]+)"') { return $Matches[1] }
    throw "Could not read version from pyproject.toml"
}

function Get-SmanpIconSrc {
    $preferred = Join-Path $Root "icons-research/option-chrome-arrows-wave-center.png"
    if (Test-Path $preferred) { return $preferred }
    $fallback = Join-Path $Root "smanp/resources/app-icon.png"
    if (Test-Path $fallback) { return (Resolve-Path $fallback).Path }
    throw "Missing app icon"
}

function Ensure-Wix {
    $wix = Get-Command wix -ErrorAction SilentlyContinue
    if (-not $wix) {
        throw @"
WiX Toolset v5 CLI ('wix') not found on PATH.
Install with:
  dotnet tool install --global wix
  wix extension add WixToolset.UI.wixext
"@
    }
    Write-Host "Using wix: $($wix.Source)"
}

if (-not $Version) { $Version = Get-SmanpVersion }
if (-not $OutDir) { $OutDir = Join-Path $Root "dist" }

$StageRoot = (Resolve-Path $StageRoot).Path
if (-not (Test-Path (Join-Path $StageRoot "runtime\python.exe"))) {
    throw "StageRoot does not look like a SMAnp Windows tree (missing runtime\python.exe): $StageRoot"
}
if (-not (Test-Path (Join-Path $StageRoot "Saint Martin ANP.bat"))) {
    throw "StageRoot missing UI launcher: $StageRoot"
}

Ensure-Wix
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

$Assets = Join-Path $OutDir "msi-assets"
if (Test-Path $Assets) { Remove-Item -Recurse -Force $Assets }
New-Item -ItemType Directory -Force -Path $Assets | Out-Null
Copy-Item -Force (Join-Path $WixDir "License.rtf") (Join-Path $Assets "License.rtf")

# Build multi-size .ico from the project PNG using the staged runtime (Pillow).
$IcoPath = Join-Path $Assets "smanp.ico"
$Python = Join-Path $StageRoot "runtime\python.exe"
& $Python -m pip install --quiet --disable-pip-version-check "Pillow>=10,<12"
$PngSrc = Get-SmanpIconSrc
$py = @"
from PIL import Image
from pathlib import Path
src = Path(r'''$PngSrc''')
dst = Path(r'''$IcoPath''')
img = Image.open(src).convert('RGBA')
sizes = [(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
img.save(dst, format='ICO', sizes=sizes)
print(f'Wrote {dst} ({dst.stat().st_size} bytes)')
"@
& $Python -c $py
if (-not (Test-Path $IcoPath)) { throw "Failed to write $IcoPath" }

$MsiName = "smanp-$Version-windows-x64.msi"
$MsiPath = Join-Path $OutDir $MsiName
if (Test-Path $MsiPath) { Remove-Item -Force $MsiPath }

$ProductWxs = Join-Path $WixDir "Product.wxs"
$WixObjDir = Join-Path $OutDir "msi-wixobj"
if (Test-Path $WixObjDir) { Remove-Item -Recurse -Force $WixObjDir }
New-Item -ItemType Directory -Force -Path $WixObjDir | Out-Null

Write-Host "Building MSI from stage: $StageRoot"
& wix build `
    -arch x64 `
    -d "Version=$Version" `
    -ext WixToolset.UI.wixext `
    -bindpath "Payload=$StageRoot" `
    -bindpath "Assets=$Assets" `
    -out $MsiPath `
    -intermediateFolder $WixObjDir `
    $ProductWxs

if ($LASTEXITCODE -ne 0) {
    throw "wix build failed with exit code $LASTEXITCODE"
}
if (-not (Test-Path $MsiPath)) {
    throw "MSI was not produced: $MsiPath"
}
$info = Get-Item $MsiPath
if ($info.Length -lt 1MB) {
    throw "MSI looks too small ($($info.Length) bytes): $MsiPath"
}

Write-Host "Built $MsiPath ($([math]::Round($info.Length / 1MB, 1)) MB)"
