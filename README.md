# in-sesh-downloader

Plugin **VST3 para FL Studio**, en desarrollo. Le pegás links de **Spotify**, **YouTube /
YouTube Music** o **SoundCloud**, baja los temas en **WAV listo para FL** (con portada y tags
adentro) y los **arrastrás desde el plugin** a la Playlist o al Channel Rack.

Todo corre en tu PC, con sus recursos: no hay servidores, ni hosting, ni nada pago.

## Estado

| Parte | Estado |
|---|---|
| Motor (bajar, convertir, etiquetar) | ✅ Funciona: es la versión de consola, en `engine/` |
| Motor manejable desde el plugin | ✅ Servidor local con progreso y cancelar, probado de verdad |
| Plugin VST3 en FL | 🟡 Compila, pasa pluginval nivel 5 y la app Standalone baja en WAV; **falta probarlo dentro de FL** |
| Instalador | 🟡 Probado en la PC de desarrollo: instala, arma el motor y la app baja; **falta probarlo en otra PC** |

## Mientras tanto: versión de consola

Doble clic en **`Downloader.cmd`**. Abre el menú de flechas de siempre (Spotify / YouTube /
SoundCloud). La guía de uso está en [engine/README.md](engine/README.md).

## Documentación

| Documento | Qué tiene |
|---|---|
| [docs/GUIA.md](docs/GUIA.md) | **Empezá por acá**: qué es cada carpeta, cómo funciona y cómo se arma |
| [docs/ARQUITECTURA.md](docs/ARQUITECTURA.md) | Las piezas (motor, plugin, instalador) y por qué se eligió cada tecnología |
| [docs/PROTOCOLO_MOTOR.md](docs/PROTOCOLO_MOTOR.md) | Cómo se hablan el plugin y el motor |
| [docs/FL_STUDIO.md](docs/FL_STUDIO.md) | Instalar y usar en FL, formatos, arrastrar |
| [docs/SETUP.md](docs/SETUP.md) | Herramientas para desarrollar (todas gratis) |
| [docs/LICENCIAS.md](docs/LICENCIAS.md) | Licencias de terceros |

## Estructura

```
engine/      Motor en Python (versión de consola completa, con tests)
plugin/      Plugin JUCE 8 / C++ (VST3 + app Standalone)
installer/   Instalador Inno Setup
scripts/     build.ps1, install-dev.ps1, check.ps1
assets/      Ícono
docs/        Documentación
```

## Licencia

[AGPLv3](LICENSE): podés usarlo, modificarlo y repartirlo, siempre compartiendo el código. Las
piezas de terceros están en [docs/LICENCIAS.md](docs/LICENCIAS.md).

## Uso responsable

Herramienta para uso personal. Respetá los derechos de autor y los términos de cada
plataforma. Nunca se descifra audio con DRM: de Spotify solo se leen los datos del tema y el
audio se busca en YouTube Music. La calidad real es la del origen (con pérdida, ~160 kbps): el
WAV es por comodidad en FL, no suma calidad.
