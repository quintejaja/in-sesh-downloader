@echo off
rem ============================================================
rem  in-sesh-downloader - doble clic para usar.
rem  La primera vez instala lo que falte: uv, ffmpeg, Python y
rem  las librerias. Despues abre el menu.
rem ============================================================
setlocal EnableExtensions
rem Algunas terminales (por ejemplo, CI) exportan NO_COLOR=1; el menu necesita colores.
set "NO_COLOR="
chcp 65001 >nul
title in-sesh-downloader
cd /d "%~dp0"

rem Donde quedan uv y ffmpeg al instalarlos (para no tener que reabrir la consola)
set "PATH=%LOCALAPPDATA%\Microsoft\WinGet\Links;%USERPROFILE%\.local\bin;%USERPROFILE%\.cargo\bin;%PATH%"

where uv >nul 2>nul
if errorlevel 1 call :install_uv
where uv >nul 2>nul
if errorlevel 1 goto :fail_uv

where ffmpeg >nul 2>nul
if errorlevel 1 call :find_ffmpeg
where ffmpeg >nul 2>nul
if errorlevel 1 (
    call :install_ffmpeg
    call :find_ffmpeg
)
where ffmpeg >nul 2>nul
if errorlevel 1 goto :fail_ffmpeg

if not exist ".venv\" (
    echo.
    echo [in-sesh-downloader] Instalando Python y librerias, puede tardar un par de minutos...
    uv sync
    if errorlevel 1 goto :fail_sync
)
if not exist ".env" copy ".env.example" ".env" >nul

:menu
uv run --quiet python -m spoti_dl.menu
if errorlevel 10 (
    call :update
    goto :menu
)
endlocal
exit /b 0

rem ------------------------------------------------------------
:install_uv
echo [in-sesh-downloader] Instalando uv...
where winget >nul 2>nul
if not errorlevel 1 (
    winget install -e --id astral-sh.uv --accept-source-agreements --accept-package-agreements
    where uv >nul 2>nul
    if not errorlevel 1 exit /b 0
)
powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex"
exit /b 0

:find_ffmpeg
rem winget agrega ffmpeg al PATH recien en consolas nuevas: lo buscamos a mano.
for /d %%D in ("%LOCALAPPDATA%\Microsoft\WinGet\Packages\Gyan.FFmpeg*") do (
    for /d %%B in ("%%D\*") do (
        if exist "%%B\bin\ffmpeg.exe" set "PATH=%%B\bin;%PATH%"
    )
)
exit /b 0

:install_ffmpeg
echo [in-sesh-downloader] Instalando ffmpeg...
where winget >nul 2>nul
if errorlevel 1 exit /b 1
winget install -e --id Gyan.FFmpeg --accept-source-agreements --accept-package-agreements
exit /b 0

:update
echo [in-sesh-downloader] Actualizando yt-dlp y ytmusicapi...
uv lock --upgrade-package yt-dlp --upgrade-package ytmusicapi
uv sync
echo.
pause
exit /b 0

rem ------------------------------------------------------------
:fail_uv
echo.
echo [ERROR] No pude instalar uv. Instalalo a mano desde https://docs.astral.sh/uv/
echo         y volve a abrir Downloader.cmd.
pause
exit /b 1

:fail_ffmpeg
echo.
echo [ERROR] No pude instalar ffmpeg automaticamente.
echo         Si acaba de instalarse, cerra esta ventana y abri Downloader.cmd de nuevo.
echo         Si no: abri una consola y corre   winget install Gyan.FFmpeg
pause
exit /b 1

:fail_sync
echo.
echo [ERROR] Fallo la instalacion de las librerias (uv sync). Revisa tu conexion.
pause
exit /b 1
