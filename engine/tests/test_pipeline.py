from pathlib import Path

import pytest

from spoti_dl import pipeline as pl
from spoti_dl.downloader import DownloadError, friendly_error
from spoti_dl.models import Match, Result, SourceAudio


def test_friendly_error():
    assert "403" in friendly_error(
        "ERROR: unable to download video data: HTTP Error 403: Forbidden"
    )
    assert "no está disponible" in friendly_error("ERROR: [youtube] x: Video unavailable")
    assert friendly_error("ERROR: algo raro\nmás") == "algo raro"


def _match(vid: str) -> Match:
    return Match(video_id=vid, title="t", artists=["a"], duration_s=1, result_type="song")


@pytest.fixture
def pipe(monkeypatch):
    monkeypatch.setattr(pl, "RETRY_WAIT_S", 0)
    p = pl.Pipeline.__new__(pl.Pipeline)  # sin Matcher real
    p.opts = pl.Options(out_dir=Path("out"))
    return p


def _fake_download(monkeypatch, errors: dict[str, list[str]]):
    """errors[video_id] = lista de errores a tirar en orden; vacía = éxito."""
    calls: list[str] = []

    def fake(match, tmp, cookies=None, on_progress=None, cancel=None):
        calls.append(match.video_id)
        queue = errors.get(match.video_id, [])
        if queue:
            raise DownloadError(queue.pop(0))
        return SourceAudio(path=tmp / "x.opus", codec="opus", bitrate_kbps=130, sample_rate=48000)

    monkeypatch.setattr(pl, "download_audio", fake)
    return calls


def test_retry_same_video_on_403(pipe, monkeypatch, track):
    calls = _fake_download(monkeypatch, {"a": ["HTTP Error 403: Forbidden"]})
    res = Result(track=track, match=_match("a"))
    pipe._download_with_retries(res, Path("."))
    assert calls == ["a", "a"]


def test_fallback_to_alternative(pipe, monkeypatch, track):
    calls = _fake_download(monkeypatch, {"a": ["403", "403"]})
    res = Result(track=track, match=_match("a"), alternatives=[_match("b")])
    pipe._download_with_retries(res, Path("."))
    assert calls == ["a", "a", "b"] and res.match.video_id == "b"


def test_unavailable_skips_retry_of_same_video(pipe, monkeypatch, track):
    calls = _fake_download(monkeypatch, {"a": ["Video unavailable"]})
    res = Result(track=track, match=_match("a"), alternatives=[_match("b")])
    pipe._download_with_retries(res, Path("."))
    assert calls == ["a", "b"]


def test_all_fail_gives_friendly_message(pipe, monkeypatch, track):
    _fake_download(monkeypatch, {"a": ["HTTP Error 403: Forbidden"] * 3})
    res = Result(track=track, match=_match("a"))
    with pytest.raises(DownloadError, match="Rechazaron la descarga"):
        pipe._download_with_retries(res, Path("."))
