# Chequeo completo antes de un commit o PR: tests y estilo del motor, y build del plugin si
# hay compilador. Uso:  .\scripts\check.ps1   (-SkipPlugin para saltear el C++)
param([switch]$SkipPlugin)
$ErrorActionPreference = 'Stop'
$root = Join-Path $PSScriptRoot '..' | Resolve-Path
$failed = @()

Push-Location (Join-Path $root 'engine')
try {
    Write-Host '== Motor: tests' -ForegroundColor Cyan
    uv run pytest -q; if ($LASTEXITCODE) { $failed += 'pytest' }
    Write-Host '== Motor: ruff' -ForegroundColor Cyan
    uv run ruff check .; if ($LASTEXITCODE) { $failed += 'ruff check' }
    uv run ruff format --check .; if ($LASTEXITCODE) { $failed += 'ruff format' }
} finally { Pop-Location }

if (-not $SkipPlugin) {
    Write-Host '== Plugin: build' -ForegroundColor Cyan
    try { & (Join-Path $PSScriptRoot 'build.ps1') } catch { Write-Host $_ -ForegroundColor Red; $failed += 'build' }
    $pluginval = Get-Command pluginval -ErrorAction SilentlyContinue
    if (-not $pluginval) { $pluginval = Get-Command (Join-Path $HOME '.local\pluginval\pluginval.exe') -ErrorAction SilentlyContinue }
    $vst3 = Join-Path $root 'plugin\build\Downloader_artefacts\Release\VST3\in-sesh-downloader.vst3'
    if ($pluginval -and (Test-Path $vst3)) {
        Write-Host '== Plugin: pluginval' -ForegroundColor Cyan
        & $pluginval.Source --validate-in-process --strictness-level 5 --skip-gui-tests $vst3
        if ($LASTEXITCODE) { $failed += 'pluginval' }
    } elseif (-not $pluginval) { Write-Host '(pluginval no está en el PATH: lo salteo)' -ForegroundColor Yellow }
}

if ($failed) { Write-Host "`nFalló: $($failed -join ', ')" -ForegroundColor Red; exit 1 }
Write-Host "`nTodo en verde." -ForegroundColor Green
