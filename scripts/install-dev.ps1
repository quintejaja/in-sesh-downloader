# Copia el in-sesh-downloader.vst3 compilado a C:\Program Files\Common Files\VST3 (pide permiso de admin).
# Cerrá FL Studio antes: FL bloquea el archivo mientras lo tiene cargado.
param([ValidateSet('Release', 'Debug')] [string]$Config = 'Release')
$ErrorActionPreference = 'Stop'
$src = Join-Path $PSScriptRoot "..\plugin\build\Downloader_artefacts\$Config\VST3\in-sesh-downloader.vst3"
if (-not (Test-Path $src)) { throw "No está compilado todavía: corré .\scripts\build.ps1 primero." }
$src = (Resolve-Path $src).Path
$dst = Join-Path $env:CommonProgramFiles 'VST3\in-sesh-downloader.vst3'

if (Get-Process FL64, FL -ErrorAction SilentlyContinue) {
    throw 'FL Studio está abierto. Cerralo y volvé a correr esto.'
}

$cmd = "if (Test-Path '$dst') { Remove-Item -Recurse -Force '$dst' }; " +
       "New-Item -ItemType Directory -Force (Split-Path '$dst') | Out-Null; " +
       "Copy-Item -Recurse '$src' '$dst'"
$p = Start-Process powershell -Verb RunAs -Wait -PassThru -WindowStyle Hidden `
    -ArgumentList '-NoProfile', '-Command', $cmd
if ($p.ExitCode -ne 0 -or -not (Test-Path $dst)) { throw 'No se pudo copiar (¿cancelaste el permiso?).' }
Write-Host "Instalado en $dst" -ForegroundColor Green
Write-Host 'En FL: Options > Manage plugins > Find installed plugins.'
