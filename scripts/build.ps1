[CmdletBinding()]
param(
    [switch]$SkipTests
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $Root

$Python = Join-Path $Root '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $Python)) {
    throw "Virtual environment not found: $Python. Create it with 'python -m venv .venv' and install requirements-dev.txt."
}

$BuildTemp = Join-Path $Root '.build-tmp'
New-Item -ItemType Directory -Force -Path $BuildTemp | Out-Null
$env:TEMP = $BuildTemp
$env:TMP = $BuildTemp

if (-not $SkipTests) {
    Write-Host '==> Running automated tests'
    & $Python -m pytest -q
    if ($LASTEXITCODE -ne 0) {
        throw 'Tests failed; build aborted.'
    }
}

Write-Host '==> Building portable folder with PyInstaller'
& $Python -m PyInstaller --noconfirm --clean BatchRenamer.spec
if ($LASTEXITCODE -ne 0) {
    throw 'PyInstaller build failed.'
}

Write-Host '==> Packaging GitHub Release files'
& $Python scripts\package_release.py
if ($LASTEXITCODE -ne 0) {
    throw 'Release packaging failed.'
}

Write-Host ''
Write-Host 'Build complete. Output files in release\:'
Get-ChildItem -LiteralPath (Join-Path $Root 'release') |
    Select-Object Name, @{
        Name = 'SizeMB'
        Expression = { if ($_.PSIsContainer) { '' } else { [math]::Round($_.Length / 1MB, 2) } }
    } |
    Format-Table -AutoSize
