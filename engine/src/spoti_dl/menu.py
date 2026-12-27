"""Menú interactivo: todo se elige con flechas + Enter (lo abre Downloader.cmd).

Al abrir se elige el modo (Spotify, YouTube o SoundCloud). El modo cambia colores, textos y
opciones; los links de cualquiera de los servicios se bajan igual en todos los modos.

Códigos de salida que entiende Downloader.cmd:
  0  = salir
  10 = actualizar yt-dlp y volver a abrir el menú (se hace desde el .cmd para no pisar
       archivos en uso).
"""

from __future__ import annotations

import os
import sys
import webbrowser
from pathlib import Path

import typer
from rich.panel import Panel

from . import APP_NAME, __version__, ui
from .cli import (
    SOUNDCLOUD_ORANGE,
    SPOTIFY_GREEN,
    YOUTUBE_RED,
    console,
    get,
    info,
    list_tracks,
)
from .config import env_path, load_config, save_setting
from .links import find_all

EXIT_UPDATE = 10
DEFAULT_OUT = "downloads"
MODES = {  # modo → (nombre, color de acento)
    "spotify": ("Spotify", SPOTIFY_GREEN),
    "youtube": ("YouTube", YOUTUBE_RED),
    "soundcloud": ("SoundCloud", SOUNDCLOUD_ORANGE),
}
_mode = "spotify"  # modo actual (lo cambia _choose_mode)


def _set_mode(mode: str) -> None:
    global _mode
    _mode = mode if mode in MODES else "spotify"
    ui.set_accent(MODES[_mode][1], console)


def _clear() -> None:
    """console.clear() deja restos en la consola clásica de Windows; cls limpia de verdad."""
    if os.name == "nt" and ui.interactive():
        os.system("cls")
    else:
        console.clear()


def _header() -> None:
    cfg = load_config()
    lines = [
        f"[dim]Modo:[/]     [bold accent]{MODES[_mode][0]}[/]",
        f"[dim]Formato:[/]  [bold]{cfg.fmt.upper()}[/] {cfg.bits}-bit · {cfg.jobs} a la vez",
        f"[dim]Carpeta:[/]  [bold]{cfg.out_dir.resolve()}[/]",
    ]
    if _mode == "spotify":
        keys = "[green]sí[/]" if cfg.has_spotify_api else "[yellow]no (opción Claves)[/]"
        lines.append(f"[dim]Claves Spotify:[/] {keys}")
    console.print(
        Panel.fit(
            "\n".join(lines),
            title=f"[bold]{APP_NAME} {__version__}[/]",
            border_style="accent",
        )
    )


def _short(url: str) -> str:
    for prefix in ("https://open.spotify.com/", "https://www.youtube.com/",
                   "https://music.youtube.com/", "https://soundcloud.com/",
                   "https://on.soundcloud.com/"):  # fmt: skip
        url = url.replace(prefix, "")
    return url


def _ask_links(single: bool = False) -> list[str]:
    """Primero ofrece los links que haya en el portapapeles; si no, los pide a mano."""
    copied = find_all(ui.clipboard_text())
    if single:
        copied = copied[:1]
    if copied:
        preview = ", ".join(_short(u) for u in copied[:3]) + (" …" if len(copied) > 3 else "")
        how = ui.select(
            "Encontré links copiados",
            [
                (f"Usar {'el link copiado' if single else f'los {len(copied)} link(s) copiados'}"
                 f"  ({preview})", "clip"),
                ("Pegar / escribir otros", "manual"),
                ("Cancelar", "cancel"),
            ],
            console,
        )  # fmt: skip
        if how == "clip":
            console.print(f"[green]{len(copied)} link(s) cargado(s).[/]")
            return copied
        if how != "manual":
            return []

    service = MODES[_mode][0]
    if single:
        console.print(f"Pegá el link de {service} [dim](Ctrl+V o clic derecho)[/] y Enter:")
    else:
        console.print(
            f"Pegá uno o varios links de {service} [dim](Ctrl+V o clic derecho)[/]. "
            "Cuando termines, Enter con la línea vacía."
        )
    links: list[str] = []
    while True:
        text = ui.line("link", console)
        if text is None:  # Esc / Ctrl+C
            return []
        if not text.strip():
            if links or single:
                break
            continue
        new = [u for u in find_all(text) if u not in links]
        if not new:
            console.print("[red]Ahí no hay ningún link de Spotify, YouTube ni SoundCloud.[/]")
        links += new
        if single and links:
            links = links[:1]
            break
    if links:
        console.print(f"[green]{len(links)} link(s) cargado(s).[/]")
    return links


def _run_command(fn, **kwargs) -> None:
    """Llama un comando de cli.py capturando sus Exit/errores para volver al menú."""
    try:
        fn(**kwargs)
    except typer.Exit:
        pass
    except typer.TyperException as e:
        msg = e.format_message() if hasattr(e, "format_message") else str(e)
        console.print(f"[red]{msg}[/]")
    except KeyboardInterrupt:
        console.print("\n[yellow]Cancelado.[/]")


def _get_defaults(**overrides) -> dict:
    params = dict(
        links=None, input_file=None, pick=False, only=None, exclude=None, jobs=None, fmt=None,
        out=None, bits=None, cookies=None, dry_run=False, skip_existing=True,
        open_folder=True,
    )  # fmt: skip
    params.update(overrides)
    return params


# ---------------------------------------------------------------- acciones


def _download_links() -> None:
    if links := _ask_links():
        _run_command(get, **_get_defaults(links=links))


def _download_pick() -> None:
    if links := _ask_links(single=True):
        _run_command(get, **_get_defaults(links=links, pick=True))


def _preview() -> None:
    links = _ask_links(single=True)
    if not links:
        return
    if _mode == "soundcloud":  # no hay nada que buscar: el link ya dice qué tema bajar
        _run_command(list_tracks, links=links, input_file=None)
        return
    question = (
        "¿Buscar también en YouTube Music? (más lento)"
        if _mode == "spotify"
        else "¿Completar álbum y año desde YouTube Music? (más lento)"
    )
    deep = ui.confirm(question, console, default=False)
    if deep is None:
        return
    if deep:
        _run_command(info, link=links[0])
    else:
        _run_command(list_tracks, links=links, input_file=None)


def _change_folder() -> None:
    cfg = load_config()
    music = Path.home() / "Music" / APP_NAME
    console.print(f"Carpeta actual: [bold]{cfg.out_dir.resolve()}[/]")
    how = ui.select(
        "¿Cómo querés elegir la carpeta?",
        [
            ("Elegir con una ventana (explorador de Windows)", "window"),
            ("Pegar o escribir la ruta", "text"),
            (f"Usar la carpeta Música  ({music})", "music"),
            (f"Volver a la de siempre  ({Path(DEFAULT_OUT).resolve()})", "default"),
            ("Cancelar", "cancel"),
        ],
        console,
    )
    new: Path | None = None
    if how in (None, "cancel"):
        return
    if how == "window":
        new = ui.pick_folder(cfg.out_dir)
        if new is None:
            console.print("[yellow]No elegiste ninguna carpeta.[/]")
    elif how == "text":
        raw = ui.line("Pegá la ruta de la carpeta (Ctrl+V)", console)
        new = Path(raw.strip().strip('"')) if raw and raw.strip() else None
    elif how == "music":
        new = music
    elif how == "default":
        new = Path(DEFAULT_OUT)
    if new is None:
        return
    try:
        new.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        console.print(f"[red]No puedo usar esa carpeta:[/] {e}")
        return
    save_setting("SPOTI_OUT_DIR", str(new))
    console.print(f"[green]Listo. Ahora se baja en:[/] [bold]{new.resolve()}[/]")


def _settings() -> None:
    while True:
        _clear()
        _header()
        cfg = load_config()
        choice = ui.select(
            "Opciones",
            [
                (f"Formato: {cfg.fmt.upper()}", "fmt"),
                (f"Bits: {cfg.bits}", "bits"),
                (f"Temas a la vez: {cfg.jobs}", "jobs"),
                (f"Carpeta de descarga: {cfg.out_dir.resolve()}", "folder"),
                ("← Volver", "back"),
            ],
            console,
        )
        if choice in (None, "back"):
            return
        if choice == "fmt":
            v = ui.select(
                "Formato de salida",
                [
                    ("WAV  (compatible con todo; tags en ID3 + RIFF)", "wav"),
                    ("FLAC (sin pérdida, ocupa ~la mitad, tags perfectos)", "flac"),
                ],
                console,
                default=cfg.fmt,
            )
            if v:
                save_setting("SPOTI_FORMAT", v)
        elif choice == "bits":
            v = ui.select(
                "Profundidad de bits",
                [
                    ("16-bit (recomendado: el origen no tiene más resolución)", 16),
                    ("24-bit (solo si tu programa lo pide)", 24),
                ],
                console,
                default=cfg.bits,
            )
            if v:
                save_setting("SPOTI_BITS", str(v))
        elif choice == "jobs":
            v = ui.select(
                "¿Cuántos temas bajar a la vez?",
                [(f"{n}{'  (recomendado)' if n == 3 else ''}", n) for n in range(1, 9)],
                console,
                default=cfg.jobs,
            )
            if v:
                save_setting("SPOTI_JOBS", str(v))
        elif choice == "folder":
            _change_folder()


def _spotify_keys() -> None:
    console.print(
        Panel.fit(
            "1. Se abre developer.spotify.com → iniciá sesión → [bold]Create app[/]\n"
            "2. Nombre: cualquiera · Redirect URI: [bold]http://127.0.0.1:8888/callback[/]"
            " · tildá [bold]Web API[/] → Save\n"
            "3. Entrá a la app → [bold]Settings[/] → copiá Client ID y Client secret",
            title="Claves de Spotify (gratis)",
        )
    )
    open_page = ui.confirm("¿Abro la página?", console)
    if open_page is None:
        return
    if open_page:
        webbrowser.open("https://developer.spotify.com/dashboard")
    cid = ui.line("Client ID (Ctrl+V; vacío = dejar como está)", console)
    if cid is None:
        return
    secret = ui.line("Client secret (Ctrl+V)", console) if cid.strip() else ""
    if secret is None:
        return
    if cid and cid.strip() and secret and secret.strip():
        save_setting("SPOTIFY_CLIENT_ID", cid.strip())
        save_setting("SPOTIFY_CLIENT_SECRET", secret.strip())
        console.print(f"[green]Guardado en {env_path()}[/]")
    else:
        console.print("[yellow]No cambié nada.[/]")


def menu_options(mode: str) -> list[tuple[str, object]]:
    """Opciones del menú principal según el modo."""
    if mode == "soundcloud":
        items = [
            ("Bajar links (temas, álbumes y playlists)", _download_links),
            ("Bajar set / álbum eligiendo temas", _download_pick),
            ("Ver temas (sin bajar)", _preview),
        ]
    elif mode == "youtube":
        items = [
            ("Bajar links (videos, playlists, álbumes de YT Music)", _download_links),
            ("Bajar playlist / álbum eligiendo temas", _download_pick),
            ("Ver temas (sin bajar)", _preview),
        ]
    else:
        items = [
            ("Bajar links (uno o varios, todos juntos)", _download_links),
            ("Bajar playlist / álbum eligiendo temas", _download_pick),
            ("Ver qué encuentra (sin bajar)", _preview),
        ]
    items += [
        ("Cambiar carpeta de descarga", _change_folder),
        ("Opciones (formato, bits, temas a la vez)", _settings),
    ]
    if mode == "spotify":
        items.append(("Claves de Spotify", _spotify_keys))
    items += [
        ("Cambiar de modo (Spotify / YouTube / SoundCloud)", "mode"),
        ("Actualizar el motor de descarga", "update"),
        ("Salir", "exit"),
    ]
    return items


def _choose_mode() -> str | None:
    """Pantalla inicial. Devuelve el modo elegido, o None para salir."""
    _set_mode(load_config().mode)
    _clear()
    console.print(Panel.fit(f"[bold]{APP_NAME} {__version__}[/]", border_style="accent"))
    mode = ui.select(
        "¿Qué querés bajar?",
        [
            ("Spotify  (temas, álbumes y playlists)", "spotify"),
            ("YouTube  (videos, playlists y álbumes de YouTube Music)", "youtube"),
            ("SoundCloud  (temas, álbumes y playlists)", "soundcloud"),
            ("Salir", "exit"),
        ],
        console,
        default=_mode,
        escape=False,
    )
    if mode in (None, "exit"):
        return None
    save_setting("SPOTI_MODE", mode)
    _set_mode(mode)
    return mode


def main() -> int:
    if _choose_mode() is None:
        return 0
    last = None
    while True:
        _clear()
        _header()
        action = ui.select("¿Qué hacemos?", menu_options(_mode), console, default=last)
        if action is None or action == "mode":  # Esc vuelve a elegir el modo
            if _choose_mode() is None:
                return 0
            last = None
            continue
        if action == "exit":
            return 0
        if action == "update":
            return EXIT_UPDATE
        last = action
        try:
            action()
        except KeyboardInterrupt:
            console.print("\n[yellow]Cancelado.[/]")
        except Exception as e:  # el menú no se tiene que caer nunca
            console.print(f"[red]Error inesperado:[/] {e}")
        if action in (_settings, _change_folder):
            continue  # vuelven solos al menú
        ui.wait_key("Enter o Esc para volver al menú...", console)


def run() -> None:
    sys.exit(main())


if __name__ == "__main__":
    run()
