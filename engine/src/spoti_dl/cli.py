"""CLI: `downloader get <links...>`, `list` e `info`. Acepta links de Spotify, YouTube y
SoundCloud, mezclados."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.progress import BarColumn, MofNCompleteColumn, Progress, TextColumn, TimeElapsedColumn
from rich.table import Table
from rich.theme import Theme

from . import APP_NAME, __version__, sources, youtube
from .config import load_config
from .convert import SAMPLE_RATES, ConvertError, require_ffmpeg
from .jobs import dedupe, run_job
from .links import detect
from .models import Match, Result, Track
from .sources import LINK_ERRORS

LINKS_HELP = "Links de Spotify, YouTube o SoundCloud"

app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    help="Links de Spotify, YouTube o SoundCloud -> WAV/FLAC con portada y tags.",
)
for _stream in (sys.stdout, sys.stderr):
    # La consola de Windows (cp1252) no puede imprimir ✓/✗ ni algunos títulos.
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")


def _enable_windows_colors() -> None:
    """Activa el modo VT de la consola de Windows; sin esto Rich usa 16 colores
    y el verde de Spotify se ve como el verde/amarillo básico."""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        k32 = ctypes.windll.kernel32
        for std in (-11, -12):  # stdout, stderr
            handle = k32.GetStdHandle(std)
            mode = ctypes.c_uint32()
            if k32.GetConsoleMode(handle, ctypes.byref(mode)):
                k32.SetConsoleMode(handle, mode.value | 0x0004)  # VIRTUAL_TERMINAL_PROCESSING
    except Exception:
        pass


_enable_windows_colors()
SPOTIFY_GREEN = "#1db954"
# "green" redefinido: todo lo verde (marcos, ✓, mensajes) sale en el verde de Spotify.
YOUTUBE_RED = "#ff0033"
SOUNDCLOUD_ORANGE = "#ff5500"
console = Console(
    theme=Theme({"green": SPOTIFY_GREEN, "bar.complete": SPOTIFY_GREEN, "accent": SPOTIFY_GREEN})
)


def _fmt_time(ms: int) -> str:
    s = round(ms / 1000)
    return f"{s // 60}:{s % 60:02d}"


def _collect(links: list[str]) -> list[Track]:
    """Lee cada link con la lógica de su servicio (Spotify, YouTube o SoundCloud), en orden."""
    cfg = load_config()
    if "spotify" in (detect(raw) for raw in links) and not cfg.has_spotify_api:
        console.print(
            "[yellow]Sin claves de Spotify: uso la página pública de Spotify "
            "(menos datos, sin ISRC).[/]"
        )
    tracks: list[Track] = []
    for raw in links:
        _service, name = sources.describe(raw)
        with console.status(f"Leyendo {name}..."):
            found = sources.fetch(raw, cfg)
        console.print(f"[green]✓[/] {name}: {len(found)} tema(s)")
        tracks += found
    return tracks


def _quality(res: Result) -> str:
    if not res.source:
        return "-"
    kbps = f"{res.source.bitrate_kbps:.0f} kbps" if res.source.bitrate_kbps else "? kbps"
    khz = f"{res.source.sample_rate / 1000:g} kHz" if res.source.sample_rate else ""
    return f"{res.source.codec} {kbps} {khz}".strip()


def _summary(results: list[Result]) -> None:
    table = Table(title="Resumen", show_lines=False, expand=True)
    table.add_column("#", justify="right", style="dim")
    table.add_column("Tema", overflow="fold")
    table.add_column("Fuente", overflow="fold")
    table.add_column("Origen", style="cyan")
    table.add_column("Estado", overflow="fold")
    for i, r in enumerate(results, 1):
        if r.match and (r.track.youtube_id or r.track.soundcloud_url):
            match = f"{r.match.title} [dim](tu link)[/]"
        elif r.match:
            match = f"{r.match.title} [dim]({r.match.score:.2f})[/]"
        else:
            match = "-"
        if r.error:
            status = f"[red]✗ {r.error}[/]"
        elif r.skipped:
            status = "[yellow]ya existía[/]"
        else:
            status = f"[green]✓[/] {r.output.name}" if r.output else "-"
        table.add_row(str(i), f"{r.track.artist} - {r.track.title}", match, _quality(r), status)
    console.print(table)


def _read_links(links: list[str] | None, input_file: Path | None) -> list[str]:
    """Links de la línea de comandos + los de un .txt (uno por línea, # = comentario)."""
    found = list(links or [])
    if input_file:
        if not input_file.exists():
            raise typer.BadParameter(f"No existe {input_file}")
        for line in input_file.read_text(encoding="utf-8-sig").splitlines():
            line = line.split("#", 1)[0].strip()
            if line:
                found.append(line)
    if not found:
        raise typer.BadParameter("Pasá al menos un link (o un archivo con -i links.txt)")
    return found


_dedupe = dedupe


def _tracks_table(tracks: list[Track], title: str = "Temas") -> Table:
    table = Table(title=title, expand=True)
    table.add_column("#", justify="right", style="bold cyan")
    table.add_column("Tema", overflow="fold")
    table.add_column("Álbum", overflow="fold", style="dim")
    table.add_column("Dur.", justify="right")
    for i, t in enumerate(tracks, 1):
        table.add_row(str(i), f"{t.artist} - {t.title}", t.album or "-", _fmt_time(t.duration_ms))
    return table


def _select(tracks: list[Track], pick: bool, only: str | None, exclude: str | None) -> list[Track]:
    from . import ui
    from .selection import SelectionError, combine

    total = len(tracks)
    try:
        chosen = combine(only, exclude, total)
    except SelectionError as e:
        raise typer.BadParameter(str(e)) from e
    if pick:
        options = [
            (f"{i:>3}. {t.artist} - {t.title}  ({_fmt_time(t.duration_ms)})", i)
            for i, t in enumerate(tracks, 1)
            if i in chosen
        ]
        picked = ui.checkbox("Marcá los temas que querés bajar", options, console)
        if picked is None:
            raise typer.Exit(0)  # canceló
        chosen = sorted(picked)
    return [tracks[i - 1] for i in chosen]


def _run(pipe, tracks: list[Track], jobs: int) -> list[Result]:
    """Procesa todos los temas, `jobs` a la vez (ver `jobs.run_job`), con barras de rich."""
    names = {}
    from .jobs import track_key

    for t in tracks:
        names[track_key(t)] = f"{t.artist} - {t.title}"
    titles = {"search": "Buscando", "download": f"Bajando ({jobs} a la vez)"}

    with Progress(
        TextColumn("[bold]{task.description}"),
        BarColumn(),
        MofNCompleteColumn(),
        TimeElapsedColumn(),
        console=console,
    ) as progress:
        current: list = []

        def on_event(e: dict) -> None:
            kind = e["event"]
            if kind == "stage":
                for task in current:  # "Buscando" desaparece al empezar a bajar
                    progress.remove_task(task)
                current[:] = [progress.add_task(titles[e["name"]], total=e["total"])]
            elif kind == "prepared":
                progress.advance(current[0])
            elif kind in ("track_done", "track_error"):
                mark = "[red]✗[/]" if kind == "track_error" else "[green]✓[/]"
                progress.console.print(f"{mark} {names.get(e['track'], e['track'])}")
                progress.advance(current[0])

        return run_job(pipe, tracks, jobs, on_event)


@app.command("list")
def list_tracks(
    links: Annotated[list[str] | None, typer.Argument(help=LINKS_HELP)] = None,
    input_file: Annotated[
        Path | None, typer.Option("--input", "-i", help="Archivo con links.")
    ] = None,
) -> None:
    """Lista los temas numerados (para usar después con --only / --exclude)."""
    try:
        tracks = _dedupe(_collect(_read_links(links, input_file)))
    except LINK_ERRORS as e:
        console.print(f"[red]Error:[/] {e}")
        raise typer.Exit(1) from e
    console.print(_tracks_table(tracks))


@app.command()
def get(
    links: Annotated[
        list[str] | None,
        typer.Argument(help=LINKS_HELP + " (tema/video, álbum, set o playlist)."),
    ] = None,
    input_file: Annotated[
        Path | None, typer.Option("--input", "-i", help="Archivo .txt con un link por línea.")
    ] = None,
    pick: Annotated[
        bool, typer.Option("--pick", "-p", help="Mostrar la lista y elegir qué temas bajar.")
    ] = False,
    only: Annotated[str | None, typer.Option(help='Solo estos números, ej: "1-5,8".')] = None,
    exclude: Annotated[str | None, typer.Option(help='Saltear estos números, ej: "3,7".')] = None,
    jobs: Annotated[
        int | None, typer.Option("--jobs", "-j", min=1, max=8, help="Temas en paralelo [.env: 3].")
    ] = None,
    fmt: Annotated[
        str | None, typer.Option("--format", "-f", help="wav | flac [.env: wav]")
    ] = None,
    out: Annotated[Path | None, typer.Option("--out", "-o", help="Carpeta de salida.")] = None,
    bits: Annotated[int | None, typer.Option(help="Profundidad: 16 o 24 [.env: 16].")] = None,
    sample_rate: Annotated[
        int | None,
        typer.Option(
            "--sample-rate", help="44100 | 48000 | 88200 | 96000 (default: el del origen)."
        ),
    ] = None,
    cookies: Annotated[
        Path | None, typer.Option(help="cookies.txt de YouTube Music Premium (AAC 256 kbps).")
    ] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help="Solo buscar matches.")] = False,
    skip_existing: Annotated[
        bool, typer.Option("--skip-existing", help="Saltear archivos ya bajados.")
    ] = False,
    open_folder: Annotated[
        bool, typer.Option("--open", help="Abrir la carpeta al terminar si se bajó algo.")
    ] = False,
) -> None:
    """Baja uno o más links (Spotify, YouTube, SoundCloud) juntos, varios temas en paralelo."""
    from .pipeline import Options, Pipeline

    cfg = load_config()
    fmt = (fmt or cfg.fmt).lower()
    bits = bits or cfg.bits
    jobs = jobs or cfg.jobs
    if fmt not in ("wav", "flac"):
        raise typer.BadParameter("--format tiene que ser wav o flac")
    if bits not in (16, 24):
        raise typer.BadParameter("--bits tiene que ser 16 o 24")
    if sample_rate is not None and sample_rate not in SAMPLE_RATES:
        raise typer.BadParameter("--sample-rate tiene que ser 44100, 48000, 88200 o 96000")
    try:
        if not dry_run:
            require_ffmpeg()
        tracks = _dedupe(_collect(_read_links(links, input_file)))
    except (*LINK_ERRORS, ConvertError) as e:
        console.print(f"[red]Error:[/] {e}")
        raise typer.Exit(1) from e

    tracks = _select(tracks, pick, only, exclude)
    if not tracks:
        console.print("[yellow]No quedó ningún tema seleccionado.[/]")
        raise typer.Exit(0)
    console.print(f"Voy a bajar [bold]{len(tracks)}[/] tema(s) en {fmt.upper()}.")

    pipe = Pipeline(
        Options(
            out_dir=out or cfg.out_dir,
            fmt=fmt,  # type: ignore[arg-type]
            bits=bits,
            cookies=cookies or cfg.ytm_cookies,
            dry_run=dry_run,
            skip_existing=skip_existing,
            sample_rate=sample_rate,
        )
    )
    results = _run(pipe, tracks, jobs)
    _summary(results)

    from . import ui

    while True:
        # Reintentar solo fallas de descarga (las "sin match" darían lo mismo).
        retry = [i for i, r in enumerate(results) if r.error and r.match is not None]
        failed = sum(1 for r in results if r.error)
        console.print(f"Listo: {len(results) - failed} ok, {failed} con error.")
        if not retry or dry_run or not ui.interactive():
            break
        if not ui.confirm(f"¿Reintento los {len(retry)} que fallaron?", console):
            break
        again = _run(pipe, [results[i].track for i in retry], min(jobs, 2))
        for i, res in zip(retry, again, strict=True):
            results[i] = res
        _summary([results[i] for i in retry])
    if open_folder and not dry_run and any(r.output and not r.skipped for r in results):
        _open_folder(pipe.opts.out_dir)
    raise typer.Exit(1 if failed else 0)


def _open_folder(path: Path) -> None:
    """Abre la carpeta en el Explorador (solo Windows; en otros sistemas no hace nada)."""
    import os

    if os.name == "nt":
        try:
            os.startfile(path.resolve())  # type: ignore[attr-defined]
        except OSError as e:
            console.print(f"[yellow]No pude abrir la carpeta:[/] {e}")


@app.command()
def info(
    link: Annotated[str, typer.Argument(help="Link de Spotify, YouTube o SoundCloud.")],
) -> None:
    """Muestra los datos de cada tema y qué video se bajaría, sin descargar."""
    from .matcher import Matcher

    try:
        tracks = _collect([link])
    except LINK_ERRORS as e:
        console.print(f"[red]Error:[/] {e}")
        raise typer.Exit(1) from e

    matcher = Matcher()
    table = Table(expand=True)
    for col in ("#", "Tema", "Álbum", "Dur.", "ISRC", "Fuente", "Score"):
        table.add_column(col, overflow="fold")
    for t in tracks:
        if t.soundcloud_url:
            m = Match(t.soundcloud_url, t.title, t.artists, t.duration_s, "soundcloud", 1.0,
                      page_url=t.soundcloud_url)  # fmt: skip
        elif t.youtube_id:
            youtube.enrich(t, matcher.yt)
            m = Match(t.youtube_id, t.title, t.artists, t.duration_s, "video", 1.0)
        else:
            m = matcher.best(t)
        table.add_row(
            str(t.track_no or "-"),
            f"{t.artist} - {t.title}",
            f"{t.album} ({t.year[:4]})" if t.album else "-",
            _fmt_time(t.duration_ms),
            t.isrc or "-",
            f"{m.title} · {_fmt_time(int(m.duration_s * 1000))}\n[dim]{m.url}[/]"
            if m
            else "[red]sin match[/]",
            f"{m.score:.2f}" if m else "-",
        )
    console.print(table)


@app.command()
def serve(
    state_dir: Annotated[
        Path | None,
        typer.Option(help="Dónde escribir engine.json [%LOCALAPPDATA%\\in-sesh-downloader]."),
    ] = None,
    idle: Annotated[int, typer.Option(help="Segundos sin clientes antes de cerrarse.")] = 600,
) -> None:
    """Motor para el plugin de FL Studio: servidor local (127.0.0.1) con token."""
    from .server import serve as run_server

    run_server(state_dir, idle)


@app.callback(invoke_without_command=True)
def main(
    version: Annotated[bool, typer.Option("--version", help="Muestra la versión.")] = False,
) -> None:
    if version:
        console.print(f"{APP_NAME} {__version__}")
        raise typer.Exit()
