# Compila el plugin (VST3 + Standalone) en Release.
# Uso:  .\scripts\build.ps1            (o -Config Debug)
#       .\scripts\build.ps1 -Dist      para repartir: sin la ruta del motor de esta PC
param([ValidateSet('Release', 'Debug')] [string]$Config = 'Release', [switch]$Dist)
$ErrorActionPreference = 'Stop'
$plugin = Join-Path $PSScriptRoot '..\plugin' | Resolve-Path
$build = Join-Path $plugin $(if ($Dist) { 'build-dist' } else { 'build' })
$devEngine = "-DDOWNLOADER_DEV_ENGINE=$(if ($Dist) { 'OFF' } else { 'ON' })"

if (-not (Get-Command cmake -ErrorAction SilentlyContinue)) {
    $local = Join-Path $HOME '.local\bin'
    if (Test-Path (Join-Path $local 'cmake.exe')) { $env:PATH = "$local;$env:PATH" }
    else { throw 'No encuentro CMake. Instalalo con: winget install Kitware.CMake' }
}

# Compilador: Visual Studio con C++ si está; si no, el MSVC portable de ~/.local/msvc-portable.
$vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
$hasVsCpp = (Test-Path $vswhere) -and
    (& $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath)
$portable = Join-Path $HOME '.local\msvc-portable\msvc\setup_x64.bat'
$useNinja = (-not $hasVsCpp) -and (Test-Path $portable)
if ($useNinja) {
    $local = Join-Path $HOME '.local\bin'  # ninja.exe
    if (Test-Path $local) { $env:PATH = "$local;$env:PATH" }
    # Importa las variables del compilador portable a esta sesión.
    cmd /c "`"$portable`" >nul && set" | ForEach-Object {
        if ($_ -match '^([^=]+)=(.*)$') { Set-Item "env:$($Matches[1])" $Matches[2] }
    }
}

if (-not (Test-Path (Join-Path $build 'CMakeCache.txt'))) {
    if ($useNinja) { cmake -S $plugin -B $build -G Ninja "-DCMAKE_BUILD_TYPE=$Config" $devEngine }
    else { cmake -S $plugin -B $build -A x64 $devEngine }  # sin -G: el Visual Studio más nuevo con C++
    if ($LASTEXITCODE) { throw 'Falló la configuración. ¿Está instalada la carga "Desarrollo para el escritorio con C++"?' }
}
cmake --build $build --config $Config --parallel
if ($LASTEXITCODE) { throw 'Falló la compilación.' }

$vst3 = Join-Path $build "Downloader_artefacts\$Config\VST3\in-sesh-downloader.vst3"
$exe = Join-Path $build "Downloader_artefacts\$Config\Standalone\in-sesh-downloader.exe"
Write-Host "`nListo:" -ForegroundColor Green
Write-Host "  $vst3"
Write-Host "  $exe"
