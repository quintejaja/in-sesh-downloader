# Guía del proyecto, en simple

Qué es cada cosa, cómo viaja un tema desde el link hasta FL y cómo se arma el instalador.
Para el detalle técnico está [ARQUITECTURA.md](ARQUITECTURA.md).

## La idea en una línea

Pegás un link → un programa aparte lo baja en WAV → arrastrás la barra a FL.

## Las tres piezas

| Pieza | Carpeta | Qué es |
|---|---|---|
| **Plugin** | `plugin/` | La ventana que ves en FL. Muestra y arrastra; no baja nada |
| **Motor** | `engine/` | El que trabaja: lee el link, baja, convierte a WAV y le pone portada y datos |
| **Instalador** | `installer/` | Junta todo en un solo `.exe` y lo pone en su lugar |

El plugin y el motor están separados a propósito: si el motor falla, FL no se cuelga. Y cuando
YouTube cambia algo, se actualiza el motor sin reinstalar el plugin.

## Qué pasa cuando pegás un link

1. El plugin recibe el link (`plugin/src/PluginEditor.cpp`).
2. Se lo pasa al motor, que corre escondido en la misma PC (`EngineClient.cpp` → `server.py`).
3. El motor averigua qué tema es, lo baja y lo convierte. Mientras, avisa el porcentaje.
4. El plugin dibuja la barra (`TrackList.cpp`).
5. Al terminar hay un WAV en tu carpeta. Arrastrar la barra es arrastrar ese archivo.

## Mapa de carpetas

```
in-sesh-downloader/
├── plugin/src/          La ventana (C++)
│   ├── PluginEditor     pantalla: cuadro del link, carpeta, botones
│   ├── TrackList        las barras de los temas
│   ├── Theme            colores, letra, íconos  ← para cambiar la estética
│   ├── PluginProcessor  la lista de temas y los pedidos al motor
│   ├── EngineClient     enciende el motor y habla con él
│   └── Preview          el play
├── engine/src/spoti_dl/ El motor (Python): server, youtube, spotify, soundcloud, convert, tagger…
├── installer/           La receta del instalador (.iss) y el script que lo arma
├── scripts/             build (compilar), check (probar todo), install-dev (instalar para probar)
├── docs/                Esta documentación
└── Downloader.cmd       La versión vieja, de consola
```

Hay carpetas que se generan solas y **no se suben a GitHub**: `plugin/build/`, `plugin/build-dist/`, `installer/deps/`,
`installer/output/` y `engine/.venv/`. Se pueden borrar: se vuelven a crear.

## Dónde queda todo una vez instalado

| Qué | Dónde |
|---|---|
| El plugin | `C:\Program Files\Common Files\VST3\in-sesh-downloader.vst3` |
| La app, el motor y ffmpeg | `%LOCALAPPDATA%\in-sesh-downloader\` |
| La carpeta de descarga que elegiste | anotada en `%APPDATA%\in-sesh-downloader\plugin.settings` |
| Tus temas | en la carpeta que elegiste; si no elegiste, `Música\in-sesh-downloader` |

## ¿Por qué `.vst3` y no `.dll`?

**Un `.vst3` es un `.dll`** con otro nombre, dentro de una carpeta. Los `.dll` sueltos son VST2, el
formato viejo: Steinberg ya no da licencias nuevas para hacerlos.

No hace falta buscar la carpeta de FL. Los VST3 van siempre en `Common Files\VST3`, y FL busca ahí
esté donde esté instalado. El instalador lo pone en ese lugar.

## Armar el instalador

```powershell
.\scripts\check.ps1                      # tests, compilar y validar
.\installer\build-installer.ps1          # arma installer\output\in-sesh-downloader-<versión>-setup.exe
```

La versión sale de `engine/pyproject.toml`. El instalador no va en el código: se baja desde
*Releases*.
