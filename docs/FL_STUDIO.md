# in-sesh-downloader dentro de FL Studio

Guía de uso.

## Instalar el plugin

1. Correr el instalador. Pone `in-sesh-downloader.vst3` en `C:\Program Files\Common Files\VST3\`.
   Si Windows dice "Windows protegió su PC": **Más información → Ejecutar de todas formas**
   (el instalador no tiene firma paga; ver [installer/README.md](../installer/README.md)).
2. En FL: **Options → Manage plugins → Find installed plugins**. Va a aparecer **in-sesh-downloader**.
   Marcale la estrella para tenerlo a mano.
3. Abrilo desde el **Channel Rack** (botón **+** → in-sesh-downloader), como cualquier instrumento. No
   usa MIDI ni toca el audio del proyecto: su salida es solo la **preescucha**, que sale por la
   pista del Mixer a la que esté ruteado el canal.

> **Es un instrumento (generador).** Así la preescucha suena por el Mixer de FL sin
> tocar ninguna pista, se abre con un click desde el Channel Rack y no queda metido en la
> cadena de efectos de la Master. Como efecto habría que insertarlo en una pista y la
> preescucha se mezclaría con lo que pase por ella.

## Usarlo

1. Copiá un link de Spotify, YouTube o SoundCloud.
2. Pegalo en el cuadro (**Ctrl+V**): se baja solo, con su progreso. Si FL no deja pegar, tocá
   el botón **pegar**.
3. Cuando dice "Listo", **arrastrá la fila** a:
   - **Playlist**: queda como clip de audio en la pista donde lo soltás.
   - **Channel Rack**: crea un canal *Sampler* con el tema.
   - **Edison**, **Slicex** o **FPC**: para recortar o samplear.

   Podés arrastrar varias filas a la vez. El botón de **play** escucha y pausa; con la
   barra que aparece vas a cualquier parte del tema. **Esc** corta la
   preescucha o, si no está sonando nada, cancela la descarga.

## Formato de los archivos

Siempre **WAV de 24 bits**, al sample rate del proyecto de FL. Lo único que se
elige es **dónde se guardan**: botón de la **carpeta**, arriba a la derecha. Queda recordada.

- La portada y los tags van **adentro de cada archivo**. Nunca se escriben imágenes sueltas.
- Los WAV llevan tags ID3 y RIFF INFO.
- **Calidad real:** el origen es con pérdida (Opus ~160 kbps / AAC). Pasarlo a WAV de 24 bits
  no lo mejora: solo hace que el archivo sea cómodo de usar en FL.

## Tip: ver las descargas en el Browser de FL

**Options → File settings → Browser extra search folders**: agregá la carpeta de descargas
(por defecto `Música\in-sesh-downloader`). Así aparecen también en el Browser de la izquierda.

## Uso responsable

Es una herramienta para uso personal. Respetá los derechos de autor y los términos de cada
plataforma: si vas a publicar algo con un sample, conseguí la licencia correspondiente. Nunca
se descifra audio con DRM (por ejemplo, el audio de Spotify): de Spotify solo se leen los datos
del tema y el audio se busca en YouTube Music.
