"""Corre un lote de temas sin consola: informa con eventos (dicts del protocolo) y se puede
cancelar. Lo usan la consola (`cli._run`, que dibuja con rich) y el servidor (`server`).

Eventos que emite `run_job` (ver docs/PROTOCOLO_MOTOR.md; el servidor les agrega `job`):
- {"event": "stage", "name": "search" | "download", "total": n}
- {"event": "progress", "track": key, "stage": "search|download|convert|tag", "percent": x|None}
- {"event": "prepared", "track": key, "error": str}          (terminó de buscar un tema)
- {"event": "track_done", "track": key, "path": str, "skipped": bool, ...}
- {"event": "track_error", "track": key, "message": str, "cancelled": bool}
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

from .convert import ConvertError
from .downloader import DownloadError
from .models import Result, Track

Event = dict[str, Any]
Emit = Callable[[Event], None]

CANCELLED_MSG = "Cancelado"


class Cancelled(Exception):
    """El usuario canceló el trabajo."""


class CancelToken:
    def __init__(self) -> None:
        self._event = threading.Event()

    def cancel(self) -> None:
        self._event.set()

    @property
    def cancelled(self) -> bool:
        return self._event.is_set()

    def check(self) -> None:
        if self._event.is_set():
            raise Cancelled(CANCELLED_MSG)


def track_key(track: Track) -> str:
    """Id estable de un tema, el mismo en `resolve` y en `download`."""
    if track.spotify_id:
        return f"sp:{track.spotify_id}"
    if track.youtube_id:
        return f"yt:{track.youtube_id}"
    if track.soundcloud_url:
        return f"sc:{track.soundcloud_url.removeprefix('https://soundcloud.com/')}"
    return f"t:{track.artist}|{track.title}".lower()


def dedupe(tracks: list[Track]) -> list[Track]:
    seen: set[str] = set()
    unique: list[Track] = []
    for t in tracks:
        if (key := track_key(t)) not in seen:
            seen.add(key)
            unique.append(t)
    return unique


EXPECTED_ERRORS = (DownloadError, ConvertError, OSError, ValueError)


def _error_text(e: Exception) -> str:
    return str(e).splitlines()[0][:200] if str(e) else type(e).__name__


def run_job(
    pipe,
    tracks: list[Track],
    jobs: int,
    emit: Emit | None = None,
    cancel: CancelToken | None = None,
) -> list[Result]:
    """Busca todos los temas, decide carpetas con el lote entero y baja `jobs` a la vez.
    Un tema que falla no corta el lote. Devuelve los resultados en el orden original."""
    from .naming import plan_paths

    send: Emit = emit or (lambda _e: None)
    cancel = cancel or CancelToken()
    keys = [track_key(t) for t in tracks]

    def progress_for(key: str):
        def report(stage: str, percent: float | None) -> None:
            send({"event": "progress", "track": key, "stage": stage, "percent": percent})

        return report

    def safe(fn, i: int, item, *args) -> Result:
        track = item if isinstance(item, Track) else item.track
        try:
            cancel.check()
            return fn(item, *args, progress=progress_for(keys[i]), cancel=cancel)
        except Cancelled:
            return Result(track=track, error=CANCELLED_MSG)
        except EXPECTED_ERRORS as e:
            res = Result(track=track, error=_error_text(e))
            if not isinstance(item, Track):
                res.match = item.match
            return res

    def stage(name: str, fn, items: list, extra: list | None = None) -> list[Result]:
        send({"event": "stage", "name": name, "total": len(items)})
        results: dict[int, Result] = {}
        with ThreadPoolExecutor(max_workers=max(1, jobs)) as pool:
            futures = {
                pool.submit(safe, fn, i, item, *([extra[i]] if extra else [])): i
                for i, item in enumerate(items)
            }
            for fut in as_completed(futures):
                i = futures[fut]
                res = results[i] = fut.result()
                if name == "search":
                    send({"event": "prepared", "track": keys[i], "error": res.error})
                else:
                    send(_final_event(keys[i], res, pipe))
        return [results[i] for i in range(len(items))]

    prepared = stage("search", pipe.prepare, tracks)
    paths = plan_paths(pipe.opts.out_dir, [r.track for r in prepared], pipe.opts.fmt)
    return stage("download", pipe.save, prepared, paths)


def _final_event(key: str, res: Result, pipe) -> Event:
    if res.error:
        return {
            "event": "track_error",
            "track": key,
            "message": res.error,
            "cancelled": res.error == CANCELLED_MSG,
        }
    sample_rate = pipe.opts.sample_rate or (res.source.sample_rate if res.source else None)
    return {
        "event": "track_done",
        "track": key,
        "path": str(res.output) if res.output else "",
        "skipped": res.skipped,
        "format": pipe.opts.fmt,
        "bits": pipe.opts.bits,
        "sample_rate": sample_rate,
        "title": res.track.title,
        "artist": res.track.artist,
    }
