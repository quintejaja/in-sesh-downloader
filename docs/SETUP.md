# Entorno de desarrollo (Windows)

Todo es gratis y corre en tu PC.

## Para el motor

| Herramienta | Para qué | Instalar |
|---|---|---|
| Git | Versionar | `winget install Git.Git` |
| uv | Python 3.12 y las librerías del motor | `winget install astral-sh.uv` |
| ffmpeg | Conversión de audio | `winget install Gyan.FFmpeg` |

## Para el plugin

| Herramienta | Para qué | Instalar |
|---|---|---|
| Visual Studio 2022 o 2026 con **"Desarrollo para el escritorio con C++"**, **o** MSVC portable | Compilador C++ (MSVC) | Opción A: *Visual Studio Installer* → *Modificar* → marcar esa carga. Opción B: MSVC portable en `~/.local/msvc-portable/msvc` (script `portable-msvc.py --accept-license --target x64`); `build.ps1` lo usa solo con Ninja si no hay VS con C++ |
| CMake 3.25+ | Armar el proyecto | `winget install Kitware.CMake` |
| Ninja | Compilar más rápido (obligatorio con el MSVC portable) | `winget install Ninja-build.Ninja` o `ninja.exe` en `~/.local/bin` |
| pluginval | Validar el VST3 antes de abrirlo en FL | Bajar el `.zip` desde github.com/Tracktion/pluginval/releases a `~/.local/pluginval/` (`check.ps1` lo busca ahí o en el PATH) |

No hace falta bajar JUCE a mano: CMake lo trae solo (FetchContent, versión fijada
**8.0.18-security** en `plugin/CMakeLists.txt`). Se queda en JUCE 8 a propósito: su licencia
(AGPLv3 o Starter gratis) es la que está documentada en ARQUITECTURA.md.

Los Build Tools ocupan varios GB.

## Comandos

```powershell
# Motor (dentro de engine/)
cd engine
uv sync
uv run pytest
uv run ruff check . ; uv run ruff format --check .
uv run python -m spoti_dl.menu          # versión de consola

# Plugin (desde la raíz del repo)
.\scripts\build.ps1          # VS con C++ si está; si no, MSVC portable + Ninja
#  → plugin/build/Downloader_artefacts/Release/VST3/in-sesh-downloader.vst3
#  → plugin/build/Downloader_artefacts/Release/Standalone/in-sesh-downloader.exe
.\scripts\install-dev.ps1    # copia el .vst3 a Common Files\VST3 (pide admin)
.\scripts\check.ps1          # todo: tests + ruff + build + pluginval (PATH o ~/.local/pluginval)
```

## Probar en FL Studio

1. Cerrá FL antes de copiar el `.vst3`, porque FL bloquea el archivo mientras lo tiene cargado.
2. Abrí FL → **Options → Manage plugins → Find installed plugins**.
3. Para depurar: en Visual Studio, *Debug → Attach to process → FL64.exe*.
