# installer/ — instalador local (Inno Setup)

```powershell
winget install JRSoftware.InnoSetup      # una sola vez
.\installer\build-installer.ps1          # → installer\output\in-sesh-downloader-<versión>-setup.exe
```

`build-installer.ps1` baja **uv** (versión fijada) y **ffmpeg** (build "essentials" de
gyan.dev) a `installer\deps\`, compila el plugin en Release (en `plugin\build-dist`, sin la
ruta del motor de esta PC) y arma el `.exe`. Ni `deps\` ni
`output\` se suben al repo.

## Qué hace el instalador

| Qué | Dónde |
|---|---|
| `in-sesh-downloader.vst3` | `C:\Program Files\Common Files\VST3\` (por eso pide admin) |
| Motor (código Python, sin `.venv`) | `%LOCALAPPDATA%\in-sesh-downloader\engine\` |
| `uv.exe` | `%LOCALAPPDATA%\in-sesh-downloader\` |
| `ffmpeg.exe`, `ffprobe.exe` | `%LOCALAPPDATA%\in-sesh-downloader\ffmpeg\bin\` |
| `in-sesh-downloader.exe` (app Standalone) | `%LOCALAPPDATA%\in-sesh-downloader\` + menú Inicio (y escritorio, opcional) |

Al terminar corre `uv sync` para dejar listo el motor. Esto necesita internet: baja Python y
las librerías, y tarda unos minutos. Lo que pasó queda en `%LOCALAPPDATA%\in-sesh-downloader\motor.log`.
Pide una versión exacta de Python y prueba dos veces porque la protección *RedirectionGuard* de
Inno Setup no deja seguir los accesos (junctions) que crea uv: error 448. Si falla, el plugin lo vuelve a intentar solo la primera
vez que se abre ("Instalando el motor por primera vez...").

El **desinstalador** cierra el motor si está abierto y borra solo lo que instaló. Las descargas
no se tocan, estén en `Música\in-sesh-downloader` o en la carpeta que se haya elegido.

## Avisos

- **SmartScreen:** el instalador no tiene firma de código (es paga). Windows muestra
  "Windows protegió su PC". Para seguir: **Más información → Ejecutar de todas formas**.
- La parte de usuario va en el `%LOCALAPPDATA%` de quien acepta el permiso de admin. En una PC
  donde el usuario no es administrador y otra persona pone la clave, el motor quedaría en la
  cuenta de esa persona. En ese caso, instalar desde la cuenta que va a usar FL.
- Antes de instalar hay que cerrar FL Studio, porque bloquea el `.vst3`. El instalador avisa.
