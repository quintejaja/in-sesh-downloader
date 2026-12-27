# in-sesh-downloader (versión de consola)

Programa para Windows que toma links de **Spotify**, **YouTube / YouTube Music** o
**SoundCloud** (tema, video, álbum, set o playlist) y deja archivos **WAV** (o **FLAC**) con **portada y tags completos**,
listos para Winamp, foobar2000 o tu software de DJ. Se maneja con un menú de flechas: lo único
que se escribe es el link.

```
Descargas/
├── Tame Impala - Loser.wav               ← tema suelto (de playlist o link de tema)
├── Tate McRae - Housewife.wav
└── Daft Punk/
    └── Discovery (2001)/                 ← link de álbum
        ├── 01 - One More Time.wav
        └── 02 - Aerodynamic.wav          ← tags + portada dentro de cada archivo
```

## Uso rápido

**Doble clic en `Downloader.cmd`.** La primera vez instala lo que falte (uv, ffmpeg, Python y
las librerías; tarda un par de minutos). Primero elegís el modo:

> **Acceso directo en el escritorio:** clic derecho en `Downloader.cmd` → *Enviar a* →
> *Escritorio (crear acceso directo)*. Como apunta a esta carpeta, siempre abre la versión
> actual del programa. Para el ícono: *Propiedades* → *Cambiar icono* → `assets\downloader.ico`.

```
♪ ¿Qué querés bajar?
 » Spotify  (temas, álbumes y playlists)
   YouTube  (videos, playlists y álbumes de YouTube Music)
   SoundCloud  (temas, álbumes y playlists)
   Salir
```

y después el menú del modo (verde en Spotify, rojo en YouTube, naranja en SoundCloud):

```
╭──────────── in-sesh-downloader 0.3.0 ────────────╮
│ Modo:     Spotify                                │
│ Formato:  WAV 16-bit · 3 a la vez                │
│ Carpeta:  D:\Musica                               │
│ Claves Spotify: no (opción Claves)               │
╰──────────────────────────────────────────────────╯
♪ ¿Qué hacemos?
 » Bajar links (uno o varios, todos juntos)
   Bajar playlist / álbum eligiendo temas
   Ver qué encuentra (sin bajar)
   Cambiar carpeta de descarga
   Opciones (formato, bits, temas a la vez)
   Claves de Spotify
   Cambiar de modo (Spotify / YouTube / SoundCloud)
   Actualizar el motor de descarga
   Salir

   (↑ ↓ y Enter · Esc vuelve)
```

### Los tres modos

| | Spotify | YouTube | SoundCloud |
|---|---|---|---|
| Links | temas, álbumes, playlists | videos, `youtu.be`, shorts, playlists, temas y álbumes de YouTube Music | temas, sets (álbumes, EPs, playlists), links cortos `on.soundcloud.com`, privados con `s-…` |
| Datos del tema | de Spotify | de YouTube Music (título limpio, álbum, año, nº) o del título del video | de SoundCloud (artista, título limpio, año, género; álbum y nº si el set es un álbum o EP) |
| Audio | la mejor versión que encuentra en YouTube Music | **ese mismo video** (sin buscar) | **ese mismo tema** (sin buscar) |
| Portada | la del álbum | la del álbum si existe; si no, la miniatura recortada en cuadrado | la del tema (o la del álbum), 1080×1080 |

- El modo cambia colores, textos y opciones. **Un link de otro servicio se baja igual**:
  podés pegar links de Spotify, YouTube y SoundCloud mezclados en cualquier modo.
- Se abre en el último modo que usaste. **Esc** en el menú vuelve a elegir el modo.
- Con un videoclip oficial, si existe la versión de audio del mismo tema con la misma duración,
  baja esa (sin intros ni efectos del clip) y toma álbum, año y portada de YouTube Music.
- Los mixes de YouTube (listas "RD…", infinitas) no se bajan enteros: pegá el video o una
  playlist común.
- En SoundCloud, un set marcado como **álbum o EP** va a su carpeta `Artista/Álbum (Año)/` con
  los temas numerados; una **playlist** deja los temas sueltos. Los perfiles de artista
  (`soundcloud.com/artista`) no se bajan: pegá un tema o un set.
- Los temas de SoundCloud **Go+** (pagos) solo dejan escuchar 30 segundos: no se bajan (sale
  el aviso en la tabla) para no guardarte un tema cortado.

### Teclas

| Tecla | Qué hace |
|---|---|
| **↑ ↓ + Enter** | Elegir una opción |
| **Esc** | Volver atrás (en el menú principal: volver a elegir el modo) |
| **Ctrl+V** o **clic derecho** | Pegar el link |
| **Espacio / A / I** | En la lista de temas: marcar uno / todos / invertir |

### Qué hace cada opción

- **Bajar links**: si ya copiaste links (de cualquier servicio), los ofrece directamente ("Usar los N links
  copiados"). Si no, los pegás uno por línea y Enter con la línea vacía para arrancar.
- **Bajar playlist / álbum eligiendo temas**: muestra la lista con casillas y bajás solo los
  que marques.
- **Ver qué encuentra**: muestra los temas (y opcionalmente qué versión encontró en YouTube
  Music) sin bajar nada.
- **Cambiar carpeta de descarga**: con la ventana de Windows, pegando la ruta, usando
  `Música\in-sesh-downloader` o volviendo a la de siempre.
- **Opciones**: formato (WAV/FLAC), bits (16/24) y cuántos temas bajar a la vez.
- **Claves de Spotify** (solo modo Spotify): guía paso a paso para cargar las claves gratis
  (mejoran la búsqueda).
- **Cambiar de modo**: vuelve al selector (Spotify / YouTube / SoundCloud).
- **Actualizar el motor de descarga**: actualiza yt-dlp. Usala si YouTube empieza a dar
  errores.

Todo lo que cambies queda guardado en `.env`.

### Qué pasa al bajar

- Se buscan todos los temas, se bajan **3 a la vez** y al final aparece una tabla con el
  resultado de cada uno (incluida la calidad real de origen).
- **Los temas que ya tenés se saltean**: si se corta o algo falla, volvé a pegar el mismo
  link y baja solo lo que falta.
- **Si YouTube rechaza un tema** (error 403, suele ser pasajero), se reintenta solo y, si
  sigue fallando, prueba otra versión del mismo tema. Si igual queda alguno, al final pregunta
  **"¿Reintento los N que fallaron?"**. Los errores se explican en castellano.
- **Al terminar se abre sola la carpeta** con los temas (si se bajó al menos uno nuevo).

### Dónde queda cada tema

- Link de **álbum** → carpeta `Artista/Álbum (Año)/NN - Tema`.
- **Playlist** o link de **tema** → suelto en la carpeta de descargas (`Artista - Tema.wav`),
  salvo que haya 2 o más temas del mismo álbum en lo que bajás, o que esa carpeta de álbum ya
  exista: ahí van a la carpeta del álbum.
- **No se guardan imágenes sueltas**: cada archivo lleva su propia portada adentro.

### "Los WAV se ven sin foto en la carpeta"

La portada **está adentro** de cada WAV, pero el **Explorador de Windows no muestra portadas
de archivos WAV** (es una limitación de Windows). foobar2000, Winamp, MusicBee y la mayoría de
los programas de DJ sí la muestran.

Si querés verla también en el Explorador, usá **FLAC** (Opciones → Formato → FLAC): suena
exactamente igual (sin pérdida), ocupa ~35 % menos y Windows 10/11 normalmente sí muestra
su portada.
Quedate con WAV solo si algún programa tuyo no acepta FLAC.

## Cómo funciona

**Modo YouTube:** lee el video, la playlist o el álbum, completa los datos con YouTube Music y
baja ese mismo audio con yt-dlp. Desde el paso 3 de abajo es igual que el modo Spotify.

**Modo SoundCloud:** lee el tema o el set (con yt-dlp, que usa la API pública de SoundCloud) y
baja ese mismo audio. Desde el paso 3 de abajo es igual que el modo Spotify.

**Modo Spotify:**

1. **Spotify** → solo **datos** (título, artistas, álbum, nº de tema, año, ISRC, portada).
   El audio de Spotify tiene DRM y este proyecto **no** lo toca.
2. **YouTube Music** → busca la misma canción (primero por ISRC, después por artista + título)
   y elige la mejor por duración, título y artista. Guarda 2 alternativas por si falla.
3. **yt-dlp** baja el mejor audio disponible **sin re-encodear**.
4. **ffmpeg** lo pasa a WAV (o FLAC) manteniendo el sample rate original.
5. **mutagen** escribe los tags y la portada dentro de cada archivo.

## Sobre la calidad (320 kbps vs WAV)

| Fuente | Formato | Calidad |
|---|---|---|
| MP3 "320" | MP3 | Lo máximo que da MP3. Con pérdida. |
| Spotify Premium "Muy alta" | Ogg Vorbis 320 kbps | Con pérdida. |
| YouTube Music gratis | Opus ~130-160 kbps | Con pérdida. Opus es más eficiente: suena parecido a un MP3 320. |
| YouTube Music Premium (`--cookies`) | AAC 256 kbps | Con pérdida, un poco mejor. |
| SoundCloud | AAC 160 kbps (a veces MP3 128 u Opus 64 en temas viejos) | Con pérdida. Si el artista deja bajar el archivo original y SoundCloud lo da sin cuenta, se usa ese (puede ser WAV). |
| CD / compra en Bandcamp, Qobuz | FLAC/WAV 16-bit 44,1 kHz o más | **Sin pérdida**. |

**Convertir a WAV o FLAC no devuelve lo que se perdió al comprimir.** Un WAV hecho desde un
Opus de 160 kbps suena igual que ese Opus, solo que ocupa ~10 veces más. Sirve porque:
- algunos programas (DJ, edición, samplers) solo aceptan WAV/AIFF;
- evitás una segunda compresión si después lo vas a editar o re-exportar.

Por eso la tabla final muestra el **códec y bitrate reales de origen** de cada tema.

## Instalación manual (si no usás Downloader.cmd)

Requisitos: [uv](https://docs.astral.sh/uv/) y **ffmpeg** en el PATH.

```powershell
winget install astral-sh.uv
winget install Gyan.FFmpeg      # reabrí la terminal después
uv sync
copy .env.example .env
uv run python -m spoti_dl.menu  # el mismo menú que abre Downloader.cmd
```

### Claves de Spotify (opcional, recomendado)

Desde el menú: **Claves de Spotify** (te guía). A mano:

1. Entrá a <https://developer.spotify.com/dashboard> → *Create app* (cualquier nombre,
   redirect URI `http://127.0.0.1:8888/callback`, API: *Web API*).
2. Copiá *Client ID* y *Client secret* en `.env`.

Sin claves funciona igual (lee la página pública de Spotify y completa álbum, año y portada),
pero sin ISRC, así que la búsqueda en YouTube Music es un poco menos precisa.

> Spotify limita algunas playlists editoriales ("Spotify-owned") para apps nuevas.
> Si una playlist falla con 404, probá con una playlist de usuario o copiala a tu cuenta.

## Uso por línea de comandos

Todo lo del menú también se puede hacer con comandos (útil para scripts). El comando es
`downloader` (también funciona `spoti`, el nombre viejo) y acepta links de los tres servicios:

```powershell
uv run downloader get https://youtu.be/...                     # un video → WAV
uv run downloader get "https://music.youtube.com/playlist?list=OLAK5uy_..."  # álbum de YT Music
uv run downloader get <playlist de YouTube> --pick              # elegir temas
uv run downloader get <link de YouTube> <link de Spotify>       # mezclados
uv run downloader get https://soundcloud.com/artista/tema       # un tema de SoundCloud
uv run downloader get https://soundcloud.com/artista/sets/ep -f flac  # set/álbum de SoundCloud
uv run spoti get https://open.spotify.com/track/...           # un tema → WAV 16-bit
uv run spoti get https://open.spotify.com/album/... -f flac   # álbum → FLAC
uv run spoti get <link1> <link2> <link3> -o D:\Musica         # varios links, todos juntos
uv run spoti get -i links.txt -j 5                            # links desde archivo, 5 en paralelo
uv run spoti get <playlist> --skip-existing                   # retomar una playlist
uv run spoti get <link> --open                                # abrir la carpeta al terminar
uv run spoti get <link> --dry-run                             # ver qué matchea, sin bajar
uv run spoti get <link> --cookies cookies.txt                 # YT Music Premium → AAC 256
uv run spoti info <link>                                      # datos + match en tabla
```

### Elegir qué temas bajar

```powershell
uv run spoti list <playlist>                       # ver los temas numerados
uv run spoti get <playlist> --pick                 # lista con casillas
uv run spoti get <playlist> --only "1-5,8,12-"     # solo esos
uv run spoti get <playlist> --exclude "3,7"        # todos menos esos
```

Sintaxis: `1-5` rango · `8` uno solo · `12-` del 12 al final · `!3` excluir · vacío o
`todos` = todos. Con varios links, la numeración es de la lista combinada.

`links.txt`: un link por línea; lo que sigue a `#` se ignora. `--jobs/-j` (1 a 8, default 3)
controla cuántos temas se bajan a la vez. `--bits 24` no agrega resolución (el origen es con
pérdida); existe por compatibilidad con programas que piden 24-bit.

Si no pasás `-f`, `-o`, `--bits` o `-j`, se usa lo que está en `.env` (lo mismo que elegiste en
el menú).

## Tags que se escriben

| Campo | WAV (ID3v2.3) | WAV (RIFF INFO) | FLAC (Vorbis) |
|---|---|---|---|
| Título / Artista / Álbum | TIT2 / TPE1 / TALB | INAM / IART / IPRD | TITLE / ARTIST / ALBUM |
| Artista del álbum | TPE2 | – | ALBUMARTIST |
| Nº de tema / disco | TRCK / TPOS | IPRT | TRACKNUMBER / DISCNUMBER |
| Año | TDRC | ICRD | DATE |
| ISRC / Género | TSRC / TCON | – / IGNR | ISRC / GENRE |
| Portada | APIC (front cover) | – | PICTURE (type 3) |

## Problemas comunes

| Problema | Qué hacer |
|---|---|
| Un tema dio error 403 | Pasajero. Respondé "Sí" a "¿Reintento…?" o volvé a pegar el link más tarde. Si pasa seguido: **Actualizar el motor de descarga** y bajá "temas a la vez" a 2. |
| Error 429 / "verificar que no sos un bot" | YouTube te frenó por bajar mucho seguido. Esperá un rato y bajá "temas a la vez". |
| "Sin match confiable" | No encontró una versión que coincida bien. Cargá las **Claves de Spotify** (la búsqueda por ISRC es más precisa). |
| Bajó otra versión (en vivo, remix…) | Mirá con **Ver qué encuentra** antes de bajar. Por ahora no se puede elegir la versión a mano. |
| No veo la portada en la carpeta | Normal con WAV en el Explorador. Ver [arriba](#los-wav-se-ven-sin-foto-en-la-carpeta). |
| La ventana no tiene colores | Abrí `Downloader.cmd` con doble clic (algunas terminales desactivan los colores). |
| "Ese link es un mix de YouTube" | Los mixes (listas RD…) no tienen fin. Pegá el link del video o de una playlist común. |
| Un video de YouTube salió sin álbum | No es un tema de YouTube Music (video común): toma artista y tema del título del video. |
| "SoundCloud solo deja escuchar 30 segundos" | Es un tema de SoundCloud Go+ (pago). No se baja para no guardar un recorte. |
| "Ese link es un perfil de SoundCloud" | Pegá el link de un tema o de un set, no el del artista. |
| "No está disponible en tu país" | El tema está bloqueado por región (pasa en SoundCloud y YouTube). |

## Ideas para más adelante

**Mejoras recomendadas**
- [ ] **Elegir la versión a mano** cuando el match automático trae una en vivo o un remix.
- [ ] **Opción "Convertir WAV ↔ FLAC"** en el menú para lo que ya está bajado.
- [ ] **Archivo de log** (`spoti-dl.log`) para poder revisar qué pasó con un tema que falló.
- [ ] **Desempate por álbum**: preferir en YouTube Music la versión del mismo álbum.
- [ ] **"Se bajaría" en vez de ✓** en el modo de prueba (`--dry-run`), para que no confunda.
- [ ] **Reintentos ante límites de Spotify** (429) al leer playlists muy largas.

**Modo YouTube**
- [ ] **Capítulos**: un set o un álbum subido como un solo video → un archivo por capítulo.
- [ ] **Canales**: bajar todos los videos de un canal (con selección).

**Modo SoundCloud**
- [ ] **Perfiles de artista**: bajar sus temas o álbumes (con selección).
- [ ] **Cuenta de SoundCloud** (cookies) para los archivos originales que piden estar logueado
      y para Go+ en alta calidad, si tenés la suscripción.

**Más adelante**
- [ ] **Playlists `.m3u8`** al bajar una playlist, para abrirla entera en Winamp/foobar.
- [ ] **Letras sincronizadas** (`.lrc`) opcionales.
- [ ] **ReplayGain** (que todos los temas suenen a volumen parecido).
- [ ] **Géneros** desde el artista cuando el álbum no trae.
- [ ] **Sincronizar una playlist**: volver a correrla y que baje solo los temas nuevos
      (ya funciona a mano pegando el mismo link; faltaría hacerlo automático).
- [ ] **Empaquetar como `.exe`** con todo incluido, para usarlo en otra PC sin instalar nada.

## Desarrollo

Tests: `uv run pytest` · Lint: `uv run ruff check . && uv run ruff format .`

## Uso responsable

Herramienta para uso personal. Respetá los derechos de autor y los términos de servicio de
Spotify, YouTube y SoundCloud en tu país. Si te gusta un artista, comprá su música o andá a verlo en vivo.
