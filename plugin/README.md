# plugin/ — in-sesh-downloader VST3 (C++20 + JUCE 8)

Compila sin warnings y pasa `pluginval` nivel 5. La app Standalone ya se probó de punta a punta;
falta probarlo dentro de FL Studio.

## Compilar

```powershell
..\scripts\build.ps1          # Release: VST3 + in-sesh-downloader.exe (Standalone)
..\scripts\install-dev.ps1    # copia el .vst3 a Common Files\VST3 (pide admin; FL cerrado)
```

Mientras se desarrolla, el plugin usa el motor de `../engine` (ruta fija al compilar con
`DOWNLOADER_DEV_ENGINE_DIR`). El instalador se compila sin esa ruta (`build.ps1 -Dist`). Instalado, usa `%LOCALAPPDATA%\in-sesh-downloader\engine`. Se puede
forzar con las variables `DOWNLOADER_ENGINE_DIR` y `DOWNLOADER_UV`.

## Estructura

| Archivo | Responsabilidad |
|---|---|
| `CMakeLists.txt` | JUCE **8.0.18-security** por FetchContent; `juce_add_plugin` como instrumento sin MIDI, formatos `VST3 Standalone`, ícono `../assets/downloader.png` |
| `src/PluginProcessor.*` | Temas de la sesión, pedidos al motor, sample rate del proyecto, actualización automática del motor. `processBlock` solo saca la preescucha |
| `src/PluginEditor.*` | Ventana de **una sola pantalla**: temas arriba, cuadro para el link abajo (al pegar baja solo; también Enter, **>>** o **pegar**) y estado; **Esc** corta la preescucha o cancela la descarga; arrastre de archivos hacia FL |
| `src/EngineClient.*` | Encuentra o arranca el motor (`uv run ... serve`), socket a 127.0.0.1 con token, hilo lector, reconexión |
| `src/Protocol.*` | Tipos de mensajes (JSON ↔ structs), igual a `docs/PROTOCOLO_MOTOR.md` |
| `src/TrackList.*` | Temas en barras: portada, color del servicio, duración, progreso y un botón (escuchar / pausar, o reintentar si falló), barra para moverse por el tema que suena; arrastrar una o varias |
| `src/Preview.*` | Preescucha: lee el archivo en un hilo de fondo, el audio sale por `processBlock` |
| `src/CoverCache.*` | Baja y achica las portadas en segundo plano |
| `src/Theme.*` | Estilo inspirado en untitled.stream (dibujo propio, sin su código ni logo): colores, letra Arial e íconos de Phosphor. Colores: Spotify `#1db954`, YouTube `#ff0033`, SoundCloud `#ff5500` |

## Reglas propias del plugin

- Nada bloqueante en `processBlock`. El progreso y los eventos del motor llegan por un hilo
  lector y se pasan a la interfaz con `AsyncUpdater` / `MessageManager::callAsync`.
- Sin parámetros automatizables. La lista es de la sesión: no se guarda con el proyecto.
- **Sin pestañas, ajustes ni tooltips**: siempre WAV 24 bits al sample rate
  del proyecto (el original en Standalone). Lo único que se elige es la carpeta (botón de arriba a
  la derecha): se guarda en `%APPDATA%\in-sesh-downloader\plugin.settings` y viaja como `out_dir` en cada
  `download`. Si no se eligió ninguna, vale la del motor (`SPOTI_OUT_DIR`).
- Para probar la ventana sin tocar el portapapeles: variable `DOWNLOADER_TEST_LINK` + botón **pegar**;
  `DOWNLOADER_TEST_FOLDER` + botón de carpeta evita la ventana de Windows.
- Si falla una descarga, actualiza yt-dlp solo (como mucho una vez por día) y reintenta.
- Si el motor no responde, el plugin muestra el error y sigue andando. Nunca lanza
  excepciones hacia el host.
- Antes de cada PR: `..\scripts\check.ps1` (build Release + `pluginval --strictness-level 5`).
