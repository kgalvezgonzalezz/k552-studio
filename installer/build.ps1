# Builds installer\Output\K552Studio-Setup-<version>.exe
# Requirements: Python 3.10+ and Inno Setup 6 (https://jrsoftware.org/isdl.php).
# Usage: powershell -ExecutionPolicy Bypass -File installer\build.ps1
param([string]$Python = "python")
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$version = (Select-String -Path "k552\__init__.py" -Pattern '__version__ = "(.+)"').Matches[0].Groups[1].Value
Write-Host "K552 Studio $version"

# 1) Hardware-free tests: never package a broken build.
& $Python -m unittest tests.test_core
if ($LASTEXITCODE -ne 0) { throw "Tests failed" }

# 2) Isolated build environment with PyInstaller, outside the project folder
#    (keeps thousands of files out of OneDrive / git).
$work = Join-Path $env:LOCALAPPDATA "K552Studio-build"
$venv = Join-Path $work "venv"
if (-not (Test-Path "$venv\Scripts\python.exe")) {
    & $Python -m venv $venv
    & "$venv\Scripts\python.exe" -m pip install --quiet pyinstaller
}
& "$venv\Scripts\pyinstaller.exe" installer\K552Studio.spec --noconfirm --clean --distpath dist --workpath (Join-Path $work "pyi")
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }

# 3) Installer.
$iscc = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
          "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
          "$env:ProgramFiles\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw "Inno Setup 6 not found" }
& $iscc /Q "/DAppVersion=$version" installer\K552Studio.iss
if ($LASTEXITCODE -ne 0) { throw "Inno Setup failed" }

$out = Get-Item "installer\Output\K552Studio-Setup-$version.exe"
$hash = (Get-FileHash $out -Algorithm SHA256).Hash
"$hash  $($out.Name)" | Set-Content -Encoding ascii "installer\Output\SHA256SUMS.txt"
Write-Host "Done: $($out.FullName) ($([math]::Round($out.Length/1MB,1)) MB)"
Write-Host "SHA256: $hash"
