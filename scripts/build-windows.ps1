#Requires -Version 5.1
<#
.SYNOPSIS
  Builds ZOD Download Manager 2.0 (Polyglot Edition) for Windows, optionally bundles
  Python Embeddable (zero prerequisites for end-users), and compiles the Inno Setup installer.
#>
param(
    [switch]$BundlePython,
    [string]$PythonVersion = "3.12.8"
)
$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
$Dist = Join-Path $Root "dist\windows"
$BinDir = Join-Path $Dist "bin"

Write-Host "==> Preparing dist directory: $Dist" -ForegroundColor Cyan
if (Test-Path $Dist) { Remove-Item -Recurse -Force $Dist }
New-Item -ItemType Directory -Force -Path $BinDir | Out-Null

Write-Host "==> [1/5] Building Rust zdm-core.exe..." -ForegroundColor Cyan
Push-Location (Join-Path $Root "core-rust")
try {
    cargo test
    cargo build --release
    Copy-Item "target\release\zdm-core.exe" (Join-Path $BinDir "zdm-core.exe")
} finally {
    Pop-Location
}

Write-Host "==> [2/5] Building Native C Launcher (ZDM.exe)..." -ForegroundColor Cyan
if (Get-Command gcc -ErrorAction SilentlyContinue) {
    gcc -O2 -mwindows (Join-Path $Root "native-c\zdm_launcher.c") -o (Join-Path $Dist "ZDM.exe")
} else {
    Write-Warning "MinGW gcc not found; skipping native C launcher build."
}

if ($BundlePython) {
    Write-Host "==> [3/5] Downloading Python $PythonVersion Embeddable (zero-prereq runtime)..." -ForegroundColor Cyan
    $PyZip = Join-Path $env:TEMP "python-$PythonVersion-embed-amd64.zip"
    $PyUrl = "https://www.python.org/ftp/python/$PythonVersion/python-$PythonVersion-embed-amd64.zip"
    Invoke-WebRequest -Uri $PyUrl -OutFile $PyZip
    Expand-Archive -Path $PyZip -DestinationPath (Join-Path $Dist "python-embed") -Force
    Remove-Item $PyZip -Force
} else {
    Write-Host "==> [3/5] Skipping embedded Python download (pass -BundlePython to bundle)." -ForegroundColor Yellow
}

Write-Host "==> [4/5] Staging Python backend, Web UI, plugins, extensions, Native Messaging, Kotlin client, and assets..." -ForegroundColor Cyan
Copy-Item -Recurse (Join-Path $Root "backend-python")   (Join-Path $Dist "backend-python")
Copy-Item -Recurse (Join-Path $Root "frontend-web")     (Join-Path $Dist "frontend-web")
Copy-Item -Recurse (Join-Path $Root "plugins")          (Join-Path $Dist "plugins")
Copy-Item -Recurse (Join-Path $Root "extensions")       (Join-Path $Dist "extensions")
Copy-Item -Recurse (Join-Path $Root "extension-js")     (Join-Path $Dist "extension-js")
Copy-Item -Recurse (Join-Path $Root "native-messaging") (Join-Path $Dist "native-messaging")
Copy-Item -Recurse (Join-Path $Root "desktop-kotlin")   (Join-Path $Dist "desktop-kotlin")
Copy-Item -Recurse (Join-Path $Root "assets")           (Join-Path $Dist "assets")

Write-Host "==> [5/5] Compiling Inno Setup Installer..." -ForegroundColor Cyan
$Iscc = @(
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
    "${env:ProgramFiles}\Inno Setup 6\ISCC.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1

if ($Iscc) {
    & $Iscc (Join-Path $Root "installer\inno\zdm.iss")
    Write-Host "Installer built successfully in dist\installer!" -ForegroundColor Green
} else {
    Write-Warning "Inno Setup (ISCC.exe) not found. Install Inno Setup 6 and re-run to build ZDM-Setup.exe."
}
