"""Procesa temas en dos etapas, para poder decidir carpetas mirando el lote completo:

1. `prepare(track)`: completa datos (portada/año desde Spotify, álbum desde YouTube Music)
   y busca el match. Se corre para todos los temas.
2. `naming.plan_paths(...)` decide suelto vs. carpeta de álbum con todos los datos juntos.
3. `save(result, path)`: baja, convierte y escribe tags + portada embebida.

Thread-safe: `prepare` y `save` pueden llamarse desde varios hilos (`--jobs N`).
Cada hilo usa su propio `Matcher`; la cache de portadas tiene su propio lock.

Ambas etapas aceptan `progress(stage, percent)` y `cancel` (CancelToken) para quien las
maneje sin consola (ver `jobs.run_job`).
"""

from __future__ import annotations

import tempfile
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from . import youtube
from .artwork import ArtworkCache
from .convert import Format, convert
from .downloader import RETRYABLE, DownloadError, download_audio, friendly_error
from .matcher import Matcher
from .models import Match, Result, Track
from .naming import candidate_paths
from .spotify import enrich_from_embed
from .tagger import riff_info, tag_file

RETRY_WAIT_S = 2.0

Progress = Callable[[str, float | None], None]


def _no_progress(_stage: str, _percent: float | None) -> None: ...


class _Throttle:
    """Pasa el porcentaje solo cuando cambia el número entero (no inundar al cliente)."""

    def __init__(self, progress: Progress, stage: str) -> None:
        self.progress, self.stage, self.last = progress, stage, -1

    def __call__(self, percent: float) -> None:
        if int(percent) != self.last:
            self.last = int(percent)
            self.progress(self.stage, float(self.last))


@dataclass
class Options:
    out_dir: Path
    fmt: Format = "wav"
    bits: int = 16
    cookies: Path | None = None
    dry_run: bool = False
    skip_existing: bool = False
    sample_rate: int | None = None  # None = el del origen


class Pipeline:
    def __init__(self, opts: Options) -> None:
        self.opts = opts
        self.art = ArtworkCache()
        self._local = threading.local()

    @property
    def matcher(self) -> Matcher:
        if not hasattr(self._local, "matcher"):
            self._local.matcher = Matcher()
        return self._local.matcher

    def _existing(self, track: Track) -> Path | None:
        if not self.opts.skip_existing:
            return None
        return next((p for p in candidate_paths(self.opts.out_dir, track, self.opts.fmt)
                     if p.exists()), None)  # fmt: skip

    def prepare(self, track: Track, progress: Progress | None = None, cancel=None) -> Result:
        (progress or _no_progress)("search", None)
        if cancel is not None:
            cancel.check()
        res = Result(track=track)
        if found := self._existing(track):
            res.output, res.skipped = found, True
            return res
        if track.soundcloud_url:  # link de SoundCloud: ese tema, sin buscar
            res.match = Match(
                video_id=track.soundcloud_url,
                title=track.title,
                artists=track.artists,
                duration_s=track.duration_s,
                result_type="soundcloud",
                score=1.0,
                album=track.album,
                page_url=track.soundcloud_url,
            )
            return res
        if track.youtube_id:  # link de YouTube: ese video, sin buscar
            youtube.enrich(track, self.matcher.yt)
            res.match = Match(
                video_id=track.youtube_id,
                title=track.title,
                artists=track.artists,
                duration_s=track.duration_s,
                result_type="video",
                score=1.0,
                album=track.album,
            )
            if found := self._existing(track):  # con el álbum ya completo
                res.output, res.skipped = found, True
            return res
        enrich_from_embed(track)
        good = self.matcher.good(track)
        res.match, res.alternatives = (good[0], good[1:]) if good else (None, [])
        if res.match is None:
            res.error = "sin match confiable en YouTube Music"
            return res
        if not track.album and res.match.album:
            track.album = res.match.album
        if found := self._existing(track):  # ahora que sabemos el álbum
            res.output, res.skipped = found, True
        return res

    def _download_with_retries(
        self, res: Result, tmp: Path, progress: Progress = _no_progress, cancel=None
    ):
        """Mismo match 2 veces (los 403 de YouTube suelen ser pasajeros) y después los backups."""
        assert res.match is not None
        attempts = [res.match, res.match, *res.alternatives]
        dead: set[str] = set()  # videos con error no pasajero (borrado, bloqueado...)
        last: DownloadError | None = None
        for i, match in enumerate(attempts):
            if match.video_id in dead:
                continue
            if i:
                time.sleep(RETRY_WAIT_S)
            if cancel is not None:
                cancel.check()
            try:
                source = download_audio(
                    match, tmp, self.opts.cookies, _Throttle(progress, "download"), cancel
                )
                res.match = match
                return source
            except DownloadError as e:
                last = e
                if not any(k in str(e).lower() for k in RETRYABLE):
                    dead.add(match.video_id)
        assert last is not None
        raise DownloadError(friendly_error(str(last))) from last

    def save(self, res: Result, out: Path, progress: Progress | None = None, cancel=None) -> Result:
        if res.error or res.skipped or res.match is None:
            return res
        if self.opts.skip_existing and out.exists():
            res.output, res.skipped = out, True
            return res
        if self.opts.dry_run:
            res.output = out
            return res

        track = res.track
        progress = progress or _no_progress
        progress("download", 0.0)
        with tempfile.TemporaryDirectory(prefix="spoti-dl-") as tmp:
            res.source = self._download_with_retries(res, Path(tmp), progress, cancel)
            metadata = riff_info(track) if self.opts.fmt == "wav" else None
            progress("convert", 0.0)
            convert(
                res.source.path,
                out,
                self.opts.fmt,
                self.opts.bits,
                metadata,
                sample_rate=self.opts.sample_rate,
                duration_s=track.duration_s,
                on_progress=_Throttle(progress, "convert"),
                cancel=cancel,
            )

        progress("tag", None)
        tag_file(out, track, self.art.cover(track.cover_url, track.cover_is_thumb))
        res.output = out
        return res
