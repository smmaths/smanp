# Build a portable Windows zip with bundled CPython, UI .bat, CLI .cmd wrappers, and examples.
# Requires: Windows, PowerShell 5+, curl (or Invoke-WebRequest), tar.
$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$Root = Resolve-Path (Join-Path $ScriptDir "..")
$EnvFile = Join-Path $ScriptDir "python-standalone.env"

function Get-EnvDefault([string]$Name, [string]$Default) {
    $fromProcess = [Environment]::GetEnvironmentVariable($Name)
    if (-not [string]::IsNullOrWhiteSpace($fromProcess)) { return $fromProcess }
    if (Test-Path $EnvFile) {
        foreach ($line in Get-Content $EnvFile) {
            if ($line -match "^\s*#" -or $line -match "^\s*$") { continue }
            # Matches: NAME="${NAME:-value}" or NAME=value
            if ($line -match ("^\s*" + [regex]::Escape($Name) + '\s*=')) {
                if ($line -match ':-([^}"\s]+)') { return $Matches[1] }
                if ($line -match '=\s*"([^"]+)"') { return $Matches[1] }
                if ($line -match '=\s*(\S+)') { return $Matches[1].Trim('"') }
            }
        }
    }
    return $Default
}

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

function Copy-Examples([string]$Dest) {
    New-Item -ItemType Directory -Force -Path $Dest | Out-Null
    $src = Join-Path $Root "examples"
    Get-ChildItem -Path $src -Filter "*.smanp" -File | ForEach-Object {
        Copy-Item $_.FullName -Destination $Dest -Force
    }
    $sd = Join-Path $src "SuperDecisions"
    if (Test-Path $sd) {
        $sdDest = Join-Path $Dest "SuperDecisions"
        New-Item -ItemType Directory -Force -Path $sdDest | Out-Null
        Copy-Item -Path (Join-Path $sd "*") -Destination $sdDest -Recurse -Force
    }
    $count = (Get-ChildItem -Path $Dest -Recurse -File).Count
    Write-Host "Examples → $Dest ($count files)"
}

$Version = Get-SmanpVersion
$Tag = Get-EnvDefault "SMANP_PBS_TAG" "20261201"
$PyVer = Get-EnvDefault "SMANP_PBS_VERSION" "3.11.18"
$BaseUrl = Get-EnvDefault "SMANP_PBS_BASE_URL" "https://github.com/astral-sh/python-build-standalone/releases/download"
$Triple = "x86_64-pc-windows-msvc"
$Name = "cpython-${PyVer}+${Tag}-${Triple}-install_only.tar.gz"
$Url = "$BaseUrl/$Tag/$Name"

$OutDir = Join-Path $Root "dist"
$Cache = if ($env:SMANP_PBS_CACHE) { $env:SMANP_PBS_CACHE } else { Join-Path $OutDir "cache/python-standalone" }
$Stage = Join-Path ([System.IO.Path]::GetTempPath()) ("smanp-win-" + [guid]::NewGuid().ToString("N"))
$FolderName = "Saint-Martin-ANP-$Version-windows-x64"
$StageRoot = Join-Path $Stage $FolderName
$Runtime = Join-Path $StageRoot "runtime"
$ZipName = "smanp-$Version-windows-x64.zip"
$Archive = Join-Path $Cache $Name
$IconSrc = Get-SmanpIconSrc

try {
    New-Item -ItemType Directory -Force -Path $Cache, $Runtime, (Join-Path $StageRoot "bin"), (Join-Path $StageRoot "examples"), $OutDir | Out-Null

    if (-not (Test-Path $Archive)) {
        Write-Host "Downloading $Url"
        $partial = "$Archive.partial"
        Invoke-WebRequest -Uri $Url -OutFile $partial
        Move-Item -Force $partial $Archive
    } else {
        Write-Host "Using cached $Archive"
    }

    $Extract = Join-Path $Stage "py-extract"
    New-Item -ItemType Directory -Force -Path $Extract | Out-Null
    tar -xzf $Archive -C $Extract
    $PyDir = Join-Path $Extract "python"
    if (-not (Test-Path $PyDir)) { throw "Unexpected archive layout: missing python/" }
    Copy-Item -Path (Join-Path $PyDir "*") -Destination $Runtime -Recurse -Force

    $Python = Join-Path $Runtime "python.exe"
    if (-not (Test-Path $Python)) { throw "python.exe missing under runtime" }

    & $Python -m ensurepip --upgrade
    & $Python -m pip install -U pip wheel
    & $Python -m pip install --no-cache-dir "$Root"

    $siteIcon = Get-ChildItem -Path $Runtime -Recurse -Filter "app-icon.png" |
        Where-Object { $_.FullName -match '[\\/]smanp[\\/]resources[\\/]app-icon\.png$' } |
        Select-Object -First 1
    if (-not $siteIcon) { throw "Could not find smanp/resources/app-icon.png under runtime" }
    Copy-Item -Force $IconSrc $siteIcon.FullName

    # Drop caches (keep pip for rare repairs on portable trees — trim heavy ensurepip leftover only)
    Get-ChildItem -Path $Runtime -Recurse -Directory -Filter "__pycache__" -ErrorAction SilentlyContinue |
        Remove-Item -Recurse -Force -ErrorAction SilentlyContinue

    $Pythonw = Join-Path $Runtime "pythonw.exe"
    if (-not (Test-Path $Pythonw)) { $Pythonw = $Python }
    $Scripts = Join-Path $Runtime "Scripts"

    # Double-click UI launcher (no console when pythonw exists)
    $Bat = Join-Path $StageRoot "Saint Martin ANP.bat"
    @"
@echo off
setlocal
set "ROOT=%~dp0"
set "RUNTIME=%ROOT%runtime"
set "PATH=%RUNTIME%;%RUNTIME%\Scripts;%PATH%"
"%RUNTIME%\pythonw.exe" -m smanp.ui.app %*
"@ | Set-Content -Encoding ASCII -Path $Bat

    # CLI wrappers
    # Use -m so launchers stay relocatable (pip .exe scripts embed build paths).
    @"
@echo off
setlocal
set "ROOT=%~dp0.."
set "RUNTIME=%ROOT%\runtime"
set "PATH=%RUNTIME%;%RUNTIME%\Scripts;%PATH%"
"%RUNTIME%\python.exe" -m smanp.cli.main %*
"@ | Set-Content -Encoding ASCII -Path (Join-Path $StageRoot "bin\smanp.cmd")

    @"
@echo off
setlocal
set "ROOT=%~dp0.."
set "RUNTIME=%ROOT%\runtime"
set "PATH=%RUNTIME%;%RUNTIME%\Scripts;%PATH%"
"%RUNTIME%\python.exe" -m smanp.ui.app %*
"@ | Set-Content -Encoding ASCII -Path (Join-Path $StageRoot "bin\smanp-ui.cmd")

    Copy-Examples (Join-Path $StageRoot "examples")

    $Readme = @"
Saint Martin ANP $Version (windows-x64)
Agentic Analytic Network Process — Saint Martin Mathematics

Contents
--------
- Saint Martin ANP.bat — double-click to open the desktop UI
- bin\smanp.cmd , bin\smanp-ui.cmd — CLI entry points (for agents / terminals)
- runtime\ — private bundled Python and site-packages
- examples\ — sample .smanp models and SuperDecisions .sdmod import sources

CLI on PATH
-----------
Add this folder's bin\ directory to PATH, then:
  smanp --help

This build is unsigned. Windows SmartScreen may warn on first run; choose More info → Run anyway if prompted.
"@
    Set-Content -Encoding UTF8 -Path (Join-Path $StageRoot "README.txt") -Value $Readme

    $ZipPath = Join-Path $OutDir $ZipName
    if (Test-Path $ZipPath) { Remove-Item -Force $ZipPath }
    Compress-Archive -Path $StageRoot -DestinationPath $ZipPath -CompressionLevel Optimal
    Write-Host "Built $ZipPath"

    # Smoke CLI via relocatable launcher
    & $Python -m smanp.cli.main --help | Out-Null
    Write-Host "Smoke: smanp --help OK"
}
finally {
    if (Test-Path $Stage) { Remove-Item -Recurse -Force $Stage -ErrorAction SilentlyContinue }
}
