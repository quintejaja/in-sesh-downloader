"""Pipeline falso para probar `jobs` y `server` sin red ni ffmpeg."""

from __future__ import annotations

import threading
from pathlib import Path

from spoti_dl.downloader import DownloadError
from spoti_dl.models import Result, SourceAudio, Track
from spoti_dl.pipeline import Options


class FakePipeline:
    def __init__(self, opts: Options, fail: set[str] = frozenset(), gate=None) -> None:
        self.opts = opts
        self.fail = fail  # títulos que fallan al bajar
        self.gate: threading.Event | None = gate  # si está, `save` espera a que se abra
        self.saved: list[Path] = []

    def prepare(self, track: Track, progress=None, cancel=None) -> Result:
        progress("search", None)
        return Result(track=track)

    def save(self, res: Result, out: Path, progress=None, cancel=None) -> Result:
        for pct in (0, 50, 100):
            progress("download", float(pct))
        if self.gate is not None:
            while not self.gate.wait(0.01):
                cancel.check()
        cancel.check()
        if res.track.title in self.fail:
            raise DownloadError("no está disponible")
        res.source = SourceAudio(path=out, codec="opus", bitrate_kbps=130, sample_rate=48000)
        res.output = out
        self.saved.append(out)
        return res


def make_track(n: int, album: str = "") -> Track:
    return Track(
        title=f"Tema {n}", artists=["Artista"], album=album, duration_ms=1000,
        youtube_id=f"vid{n:08d}", source="playlist",
    )  # fmt: skip
