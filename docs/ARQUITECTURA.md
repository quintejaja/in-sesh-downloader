# Arquitectura

Cómo se arma **in-sesh-downloader**: un plugin VST3 para FL Studio que baja temas de Spotify,
YouTube y SoundCloud, y te deja **arrastrar el archivo terminado** a la Playlist o al Channel
Rack.

## Vista general

```
┌──────────────────────── FL Studio ────────────────────────┐
│                                                           │
│  in-sesh-downloader.vst3  (C++ / JUCE 8)                          │
│  ┌──────────────────────────────────────────────┐         │
│  │ [ link ] [Bajar] → se baja solo              │         │
│  │ Sesión:    [≡ Daft Punk - One More Time.wav] ─┼── arrastrar ──► Playlist / Channel Rack
│  └───────────────┬──────────────────────────────┘         │
│                  │ JSON por 127.0.0.1 (solo local)        │
└──────────────────┼────────────────────────────────────────┘
                   ▼
        Motor (Python, proceso aparte: `spoti_dl serve`)
        yt-dlp · ytmusicapi · API de Spotify · ffmpeg · mutagen
                   │
                   ▼
        Carpeta de descargas: WAV con portada y tags
```

Hay tres piezas:

| Pieza | Carpeta | Lenguaje | Qué hace |
|---|---|---|---|
| **Motor** | `engine/` | Python 3.12 + uv | Todo lo que ya hace la versión de consola: links, metadata, búsqueda, descarga, conversión, tags. Suma un modo servidor (`serve`) |
| **Plugin** | `plugin/` | C++20 + JUCE 8 + CMake | La ventana dentro de FL: pegar el link, progreso y temas que se arrastran |
| **Instalador** | `installer/` | Inno Setup | Pone el `.vst3` y el motor en su lugar, en una PC sin nada instalado |

## Decisiones

### 1. El plugin se hace con JUCE 8 (C++)
- Un solo código da el **VST3** para FL y una **app Standalone** (`.exe`) con la misma
  ventana. Esa app reemplaza a la "app visual" que estaba planeada para la versión de consola.
- Trae hecho lo más difícil para este proyecto, que es arrastrar archivos desde el plugin hacia
  FL (`DragAndDropContainer::performExternalDragDropOfFiles`). Es el mismo mecanismo que usa el
  Explorador de Windows, y FL lo acepta en la Playlist, el Channel Rack y Edison.
- Licencia: JUCE 8 se puede usar gratis bajo **AGPLv3** (código abierto) o con la licencia
  comercial **Starter**. Este proyecto usa **AGPLv3**.
- El SDK de VST3 es **MIT** desde la versión 3.8 (octubre 2025), así que no hay que firmar
  nada con Steinberg.
- Se descartaron:
  - **iPlug2**: licencia más libre, pero no trae hecho el arrastre de archivos hacia afuera.
  - **nih-plug** (Rust): habría que reescribir la interfaz y el arrastre a mano.

### 2. El motor sigue en Python y corre en un proceso aparte
- **yt-dlp es Python** y se actualiza seguido, porque YouTube cambia cosas todo el tiempo. Si
  el motor estuviera compilado adentro del plugin, cada arreglo de yt-dlp obligaría a recompilar
  y reinstalar el plugin.
- **Si el motor se cuelga o falla, FL sigue andando.** Un plugin que hace red y disco adentro
  del proceso de FL puede tirar abajo el proyecto entero.
- Se reutilizan tal cual los 134 tests y todas las reglas de la versión de consola.

### 3. El plugin y el motor hablan por JSON en 127.0.0.1
- El motor escucha solo en `127.0.0.1` (nunca en la red), en un puerto libre que elige al
  arrancar, y pide un token aleatorio. Ver [PROTOCOLO_MOTOR.md](PROTOCOLO_MOTOR.md).
- Un solo motor atiende a todas las instancias del plugin abiertas en FL. El puerto queda anotado
  en `%LOCALAPPDATA%\in-sesh-downloader\engine.json`.
- Escuchar en loopback no dispara el aviso del Firewall de Windows.
- Se descartaron:
  - **stdin/stdout**: no deja compartir el motor entre instancias.
  - **Python embebido**: ver el punto 2.

### 4. El hilo de audio no se toca
El plugin es un **instrumento sin MIDI** (generador del Channel Rack): no tiene entrada de
audio, y su salida estéreo es solo la preescucha (silencio el resto del tiempo). Se eligió
instrumento y no efecto para que la preescucha salga por su propia pista del Mixer sin
mezclarse con otra cosa, y para abrirlo desde el Channel Rack como cualquier herramienta.

Nada de red, disco ni esperas en `processBlock`. Todo lo que habla con el motor va en hilos
de fondo y la interfaz se actualiza con mensajes. Es la regla más importante del lado C++, porque romperla genera clicks o cuelga FL.

### 5. Formato "compatible con FL"
- FL lee WAV de cualquier sample rate y lo ajusta al proyecto. Igual conviene igualarlo para
  que la forma de onda y el tempo se vean bien desde el primer momento.
- El plugin conoce el sample rate del proyecto (`prepareToPlay`) y se lo pide al motor:
  **WAV PCM de 24 bits, al sample rate del proyecto**. No se elige.
- FLAC sigue disponible en la versión de consola.
- Ser honestos: el origen es con pérdida (Opus/AAC). 24 bits o 48 kHz no suman calidad, solo
  compatibilidad.

### 6. Distribución sin servidores ni pagos
- El instalador (Inno Setup, gratis) copia:
  - `in-sesh-downloader.vst3` en `C:\Program Files\Common Files\VST3\`;
  - el motor, `uv.exe` y `ffmpeg` en `%LOCALAPPDATA%\in-sesh-downloader\`.
- La primera vez, el motor arma su entorno con `uv sync`, igual que hoy `Downloader.cmd`.
- Después, el plugin actualiza yt-dlp solo cuando falla una descarga.
- Sin firma de código paga: Windows SmartScreen va a avisar al instalar, y se documenta cómo
  seguir.

## Estructura del repo

```
in-sesh-downloader/
├── engine/                 Motor Python (versión de consola completa)
│   ├── src/spoti_dl/       Paquete (ver engine/README.md)
│   ├── tests/
│   └── Downloader.cmd      Versión de consola, sigue funcionando
├── plugin/                 Plugin JUCE
│   ├── CMakeLists.txt
│   └── src/                PluginProcessor, PluginEditor, EngineClient, TrackList…
├── installer/              Script de Inno Setup
├── scripts/                Ayudas de desarrollo (install-dev.ps1, check.ps1…)
├── assets/                 Ícono y gráficos
├── docs/                   Esta documentación
├── Downloader.cmd          Atajo: abre la versión de consola del motor
├── LICENSE                 AGPLv3
└── README.md
```
