# Protocolo plugin ↔ motor (versión 1)

Implementado en el motor (`engine/src/spoti_dl/server.py`) y en el plugin
(`plugin/src/EngineClient.*`). Cambiar este documento antes que el código.

## Conexión

1. El plugin busca `%LOCALAPPDATA%\in-sesh-downloader\engine.json` (`{"port": 51234, "token": "…",
   "pid": 1234, "protocol": 1}`).
   - Si existe y el proceso sigue vivo, se conecta a ese motor.
   - Si no, lo arranca: `uv run --project <engine> python -m spoti_dl serve`.
2. El motor:
   - abre un socket en `127.0.0.1` con puerto `0` (el sistema elige uno libre);
   - genera un token aleatorio (`secrets.token_urlsafe(24)`);
   - escribe `engine.json` y además imprime en stdout una línea:
     `{"event":"ready","port":51234,"token":"…","protocol":1}`.
3. El primer mensaje del cliente es `hello` con el token. Sin un token válido, el motor cierra
   la conexión.
4. Cuando no queda ningún cliente conectado durante 10 minutos, el motor se cierra solo y borra
   `engine.json`.

## Formato

- Una línea JSON por mensaje, en UTF-8 y terminada en `\n`.
- **Pedidos** (cliente → motor): llevan `id` (entero) y `cmd`.
- **Respuestas**: llevan el mismo `id` y `ok: true|false`.
- **Eventos** (motor → cliente, sin `id`): llevan `event`. Se mandan a todos los clientes
  conectados.
- Códigos de error: `bad_request`, `unauthorized`, `bad_link`, `unknown_track`, `unknown_job`,
  `bad_settings`, `busy`, `internal`.
- Error:
  `{"id": 7, "ok": false, "error": {"code": "bad_link", "message": "Texto para el usuario, en español"}}`.
  El plugin muestra `message` tal cual. `code` sirve para decidir qué hacer.
- Las rutas son absolutas, con `\` de Windows dentro del JSON (escapadas como `\\`).

## Comandos

| `cmd` | Campos | Respuesta |
|---|---|---|
| `hello` | `token`, `client` (`"plugin"`, `"standalone"`, `"test"`), `version` | `protocol`, `engine_version` |
| `resolve` | `links: [str]` (texto pegado; el motor encuentra los links adentro) | `tracks: [Track]`, `warnings: [str]` |
| `download` | `tracks: [key]`, `format` (`wav`/`flac`), `bits` (16/24), `sample_rate` (null = original; 44100/48000/88200/96000), `out_dir` (null = el de ajustes), `skip_existing` (default true) | `job` (id del trabajo) |
| `cancel` | `job` | — |
| `settings_get` | — | `settings` (carpeta, formato, bits, jobs…) |
| `settings_set` | `settings` (parcial) | `settings` |
| `update` | — | `job` (actualiza yt-dlp/ytmusicapi; manda `progress` con `stage: "update"` y un `job_done` con `restart: true`: el motor se cierra apenas no hay descargas, aunque haya clientes conectados, y el plugin lo vuelve a abrir) |
| `ping` | — | — |
| `shutdown` | — | — (solo si no hay trabajos en curso) |

### `Track` (lo que devuelve `resolve`)
```json
{
  "key": "yt:dQw4w9WgXcQ",
  "service": "youtube",
  "title": "Never Gonna Give You Up",
  "artists": ["Rick Astley"],
  "album": "Whenever You Need Somebody",
  "year": "1987",
  "track_no": 1,
  "duration_s": 213,
  "cover_url": "https://…",
  "source": "album",
  "exists": "C:\\…\\Rick Astley - Never Gonna Give You Up.wav"
}
```
- `key` es estable y es lo que se manda en `download`.
- `exists` vale `null` si el archivo todavía no se bajó. Si ya está, el plugin puede ofrecerlo
  directamente para arrastrar, sin volver a bajarlo.

## Eventos

| `event` | Campos |
|---|---|
| `progress` | `job`, `track`, `stage` (`search`/`download`/`convert`/`tag`), `percent` (0–100 o null) |
| `track_done` | `job`, `track`, `path`, `format`, `sample_rate`, `bits`, `skipped`, `title`, `artist` |
| `track_error` | `job`, `track`, `message`, `cancelled` (bool) |
| `job_done` | `job`, `ok` (cantidad), `failed`, `cancelled` (bool) |
| `log` | `level`, `message` (para un panel de diagnóstico, no para el usuario) |

## Reglas

- **Un tema que falla no corta el trabajo**, igual que en la consola: genera `track_error` y
  sigue con el resto.
- Cancelar borra los `*.part.*` de ese trabajo.
- El motor nunca bloquea al cliente. Las descargas corren en el ThreadPool del pipeline y los
  eventos salen por una cola.
- Para agregar campos no hace falta cambiar la versión, porque los clientes ignoran lo que no
  conocen. Quitar o cambiar el significado de un campo sí obliga a subir `protocol`.
- Probar todo sin el plugin, con `python -m spoti_dl.client` (cliente de prueba).
