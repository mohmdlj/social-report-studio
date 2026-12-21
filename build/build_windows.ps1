param(
    [switch]$SkipInstaller
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

Write-Host "=== 1. Generating app icon ===" -ForegroundColor Cyan
python build\make_icon.py

Write-Host "=== 2. Building Windows app folder (PyInstaller) ===" -ForegroundColor Cyan
if (Test-Path "$Root\dist\SocialReportStudio") { Remove-Item "$Root\dist\SocialReportStudio" -Recurse -Force }
if (Test-Path "$Root\build\work") { Remove-Item "$Root\build\work" -Recurse -Force }
python -m PyInstaller --clean --noconfirm --workpath "$Root\build\work" --distpath "$Root\dist" "$Root\build\social_report_studio.spec"
if ($LASTEXITCODE -ne 0) { throw "PyInstaller build failed." }

Write-Host "=== 3. Creating portable ZIP ===" -ForegroundColor Cyan
$ZipPath = "$Root\dist\SocialReportStudio-Portable-win64.zip"
if (Test-Path $ZipPath) { Remove-Item $ZipPath -Force }
Compress-Archive -Path "$Root\dist\SocialReportStudio" -DestinationPath $ZipPath -CompressionLevel Optimal
Write-Host "Created: $ZipPath" -ForegroundColor Green

if (-not $SkipInstaller) {
    Write-Host "=== 4. Building Setup.exe (Inno Setup 6) ===" -ForegroundColor Cyan
    $IsccPaths = @(
        "C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
        "C:\Program Files\Inno Setup 6\ISCC.exe",
        "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
    )
    $Iscc = $IsccPaths | Where-Object { Test-Path $_ } | Select-Object -First 1
    if ($Iscc) {
        & $Iscc "$Root\build\installer.iss"
        if ($LASTEXITCODE -ne 0) { throw "Inno Setup compilation failed." }
        Write-Host "Created: $Root\dist\SocialReportStudio-Setup.exe" -ForegroundColor Green
    } else {
        Write-Warning "Inno Setup 6 (ISCC.exe) not found. Install it with: winget install JRSoftware.InnoSetup"
    }
}

Write-Host "=== Build complete ===" -ForegroundColor Green
