"""Descarga el mejor audio disponible (YouTube Music o SoundCloud) con yt-dlp, sin re-encodear."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from .models import Match, SourceAudio


class DownloadError(Exception):
    pass


class QuietLogger:
    """yt-dlp imprime "ERROR: ..." en la consola aunque esté en quiet; así no ensucia el menú.
    Los errores igual llegan como excepción y se muestran traducidos en la tabla."""

    def debug(self, msg: str) -> None: ...
    def info(self, msg: str) -> None: ...
    def warning(self, msg: str) -> None: ...
    def error(self, msg: str) -> None: ...


_FRIENDLY = [
    (("403", "forbidden"), "Rechazaron la descarga (403). Suele ser temporal: reintentá"),
    (("429", "too many requests"), "Demasiadas descargas seguidas (429): bajá 'temas a la vez'"),
    (("sign in to confirm", "not a bot"), "YouTube pide verificar que no sos un bot"),
    (("geo restriction", "from your location"), "No está disponible en tu país"),
    (("sc-preview",), "SoundCloud solo deja escuchar 30 segundos de este tema (es de Go+)"),
    (("video unavailable", "not available", "private video", "has been removed"),
     "Ese video no está disponible (borrado o bloqueado en tu país)"),
    (("timed out", "connection", "getaddrinfo", "network"), "Problema de conexión a internet"),
]  # fmt: skip

RETRYABLE = ("403", "429", "forbidden", "timed out", "connection", "too many requests")


def friendly_error(msg: str) -> str:
    """Traduce errores típicos de yt-dlp a algo entendible."""
    low = msg.lower()
    for needles, text in _FRIENDLY:
        if any(n in low for n in needles):
            return text
    first = msg.strip().splitlines()[0] if msg.strip() else "error desconocido"
    return first.removeprefix("ERROR: ")[:200]


# SoundCloud: yt-dlp ya ordena de mejor a peor (archivo original del artista > AAC 160 >
# MP3 128 > Opus 64). Los previews de 30 s (temas Go+) quedan afuera: mejor error que un recorte.
SOUNDCLOUD_FORMAT = "bestaudio[format_id!*=preview]/best[format_id!*=preview]"


def progress_percent(d: dict) -> float | None:
    """Hook de progreso de yt-dlp → porcentaje (None si no se sabe el total)."""
    if d.get("status") == "finished":
        return 100.0
    total = d.get("total_bytes") or d.get("total_bytes_estimate")
    done = d.get("downloaded_bytes")
    if d.get("status") != "downloading" or not total or done is None:
        return None
    return max(0.0, min(100.0, done * 100 / total))


def download_audio(
    match: Match,
    dest_dir: Path,
    cookies: Path | None = None,
    on_progress: Callable[[float], None] | None = None,
    cancel=None,
) -> SourceAudio:
    """`cancel` (CancelToken) corta la descarga en el próximo bloque; los archivos a medias
    quedan en `dest_dir`, que es temporal."""
    from yt_dlp import YoutubeDL
    from yt_dlp.utils import DownloadCancelled
    from yt_dlp.utils import DownloadError as YtDlpError

    def hook(d: dict) -> None:
        if cancel is not None and cancel.cancelled:
            raise DownloadCancelled("cancelado")
        if on_progress and (pct := progress_percent(d)) is not None:
            on_progress(pct)

    dest_dir.mkdir(parents=True, exist_ok=True)
    soundcloud = "soundcloud.com" in match.url
    opts = {
        # Con cookies Premium aparece AAC 256 kbps (itag 141); si no, Opus ~160 kbps (itag 251).
        "format": "bestaudio[acodec=opus]/bestaudio/best",
        "format_sort": ["abr", "asr"],
        "outtmpl": str(dest_dir / "%(id)s.%(ext)s"),
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "noplaylist": True,
        "retries": 5,
        "fragment_retries": 5,
        "logger": QuietLogger(),
        "progress_hooks": [hook],
    }
    if soundcloud:
        opts["format"] = SOUNDCLOUD_FORMAT
        del opts["format_sort"]
        cookies = None  # las cookies son de YouTube
    if cookies:
        if not cookies.exists():
            raise DownloadError(f"No existe el archivo de cookies: {cookies}")
        opts["cookiefile"] = str(cookies)
        opts["format"] = "bestaudio/best"  # dejar que gane AAC 256 si está disponible

    try:
        with YoutubeDL(opts) as ydl:
            info = ydl.extract_info(match.url, download=True)
            path = Path(ydl.prepare_filename(info))
    except DownloadCancelled:
        cancel.check()  # levanta Cancelled
        raise
    except YtDlpError as e:
        if cancel is not None and cancel.cancelled:
            cancel.check()
        if soundcloud and "requested format is not available" in str(e).lower():
            raise DownloadError("sc-preview") from e
        raise DownloadError(str(e)) from e

    if not path.exists():
        raise DownloadError(f"yt-dlp no generó el archivo esperado: {path}")
    return SourceAudio(
        path=path,
        codec=info.get("acodec") or "?",
        bitrate_kbps=info.get("abr"),
        sample_rate=info.get("asr"),
    )
