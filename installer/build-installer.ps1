# Arma installer\output\in-sesh-downloader-<versión>-setup.exe
#   1) baja uv.exe y ffmpeg (versiones fijadas) a installer\deps (no se suben al repo)
#   2) compila el plugin en Release
#   3) compila el .iss con Inno Setup (winget install JRSoftware.InnoSetup)
param([switch]$SkipBuild)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'  # con la barra, PowerShell 5 baja lentísimo
$here = $PSScriptRoot
$deps = Join-Path $here 'deps'
New-Item -ItemType Directory -Force $deps | Out-Null

$uvVersion = '0.12.7'  # la misma que se usa para desarrollar
$uvUrl = "https://github.com/astral-sh/uv/releases/download/$uvVersion/uv-x86_64-pc-windows-msvc.zip"
$ffUrl = 'https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip'

function Get-Zip([string]$url, [string]$name) {
    $zip = Join-Path $deps "$name.zip"
    $out = Join-Path $deps "_$name"
    Write-Host "Bajando $url"
    Invoke-WebRequest $url -OutFile $zip -UseBasicParsing
    # Los dos sitios publican el SHA-256 al lado del zip.
    $sums = Join-Path $deps "$name.sha256"
    Invoke-WebRequest "$url.sha256" -OutFile $sums -UseBasicParsing
    $expected = ((Get-Content $sums -Raw).Trim() -split '\s+')[0]
    Remove-Item $sums
    if ((Get-FileHash $zip).Hash -ne $expected) { Remove-Item $zip; throw "$name bajó dañado: probá de nuevo." }
    if (Test-Path $out) { Remove-Item -Recurse -Force $out }
    Expand-Archive $zip $out
    Remove-Item $zip
    return $out
}

if (-not (Test-Path (Join-Path $deps 'uv.exe'))) {
    $x = Get-Zip $uvUrl 'uv'
    Copy-Item (Get-ChildItem $x -Recurse -Filter uv.exe | Select-Object -First 1).FullName $deps
    Remove-Item -Recurse -Force $x
}
if (-not (Test-Path (Join-Path $deps 'ffmpeg\bin\ffmpeg.exe'))) {
    $x = Get-Zip $ffUrl 'ffmpeg'
    $root = (Get-ChildItem $x -Directory | Select-Object -First 1).FullName
    New-Item -ItemType Directory -Force (Join-Path $deps 'ffmpeg\bin') | Out-Null
    Copy-Item (Join-Path $root 'bin\ffmpeg.exe'), (Join-Path $root 'bin\ffprobe.exe') (Join-Path $deps 'ffmpeg\bin')
    Copy-Item (Join-Path $root 'LICENSE') (Join-Path $deps 'ffmpeg\LICENSE.txt') -ErrorAction SilentlyContinue
    Remove-Item -Recurse -Force $x
}

if (-not $SkipBuild) { & (Join-Path $here '..\scripts\build.ps1') -Config Release -Dist }

$iscc = @(
    (Get-Command iscc -ErrorAction SilentlyContinue).Source,
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
) | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
if (-not $iscc) { throw 'No encuentro Inno Setup 6. Instalalo con: winget install JRSoftware.InnoSetup' }

$version = (Select-String -Path (Join-Path $here '..\engine\pyproject.toml') -Pattern '^version = "(.+)"').Matches[0].Groups[1].Value
& $iscc "/DAppVersion=$version" (Join-Path $here 'Downloader.iss')
if ($LASTEXITCODE) { throw 'Falló Inno Setup.' }
Write-Host "Listo: $(Join-Path $here 'output')" -ForegroundColor Green
