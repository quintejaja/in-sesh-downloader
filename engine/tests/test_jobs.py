import threading
from pathlib import Path

from conftest import needs_ffmpeg
from fakes import FakePipeline, make_track

from spoti_dl.convert import build_ffmpeg_args, parse_progress
from spoti_dl.downloader import progress_percent
from spoti_dl.jobs import CANCELLED_MSG, CancelToken, dedupe, run_job, track_key
from spoti_dl.models import Track
from spoti_dl.pipeline import Options


def test_track_key_per_service(track):
    assert track_key(track) == "sp:" + "0" * 22
    assert track_key(make_track(1)) == "yt:vid00000001"
    sc = Track("t", ["a"], "", 0, soundcloud_url="https://soundcloud.com/x/y")
    assert track_key(sc) == "sc:x/y"
    assert track_key(Track("Hola", ["Ana"], "", 0)) == "t:ana|hola"


def test_dedupe_keeps_order():
    a, b = make_track(1), make_track(2)
    assert dedupe([a, b, make_track(1)]) == [a, b]


def _run(tmp_path: Path, tracks, cancel=None, **kw):
    pipe = FakePipeline(Options(out_dir=tmp_path, sample_rate=None), **kw)
    events: list[dict] = []
    lock = threading.Lock()

    def emit(e):
        with lock:
            events.append(e)

    results = run_job(pipe, tracks, 2, emit, cancel)
    return pipe, results, events


def test_run_job_events_and_order(tmp_path):
    tracks = [make_track(i) for i in range(3)]
    pipe, results, events = _run(tmp_path, tracks, fail={"Tema 1"})
    assert [r.track for r in results] == tracks
    assert [bool(r.error) for r in results] == [False, True, False]
    stages = [e for e in events if e["event"] == "stage"]
    assert [(s["name"], s["total"]) for s in stages] == [("search", 3), ("download", 3)]
    done = {e["track"]: e for e in events if e["event"] == "track_done"}
    assert set(done) == {"yt:vid00000000", "yt:vid00000002"}
    assert done["yt:vid00000000"]["path"].endswith(".wav")
    assert done["yt:vid00000000"]["sample_rate"] == 48000
    err = next(e for e in events if e["event"] == "track_error")
    assert err["track"] == "yt:vid00000001" and not err["cancelled"]
    percents = [
        e["percent"] for e in events if e["event"] == "progress" and e["stage"] == "download"
    ]
    assert 100.0 in percents


def test_run_job_cancel(tmp_path):
    cancel = CancelToken()
    cancel.cancel()
    pipe, results, events = _run(tmp_path, [make_track(1), make_track(2)], cancel)
    assert all(r.error == CANCELLED_MSG for r in results) and not pipe.saved
    assert all(e["cancelled"] for e in events if e["event"] == "track_error")


def test_ffmpeg_args_sample_rate_and_progress(tmp_path):
    args = build_ffmpeg_args(tmp_path / "a.opus", tmp_path / "a.wav", "wav", 24,
                             sample_rate=48000, progress=True)  # fmt: skip
    assert args[args.index("-ar") + 1] == "48000"
    assert args[args.index("-progress") + 1] == "pipe:1"
    assert args.index("-progress") < args.index("-i")
    assert "-ar" not in build_ffmpeg_args(tmp_path / "a", tmp_path / "b.wav", "wav")


def test_ffmpeg_args_rejects_odd_rate(tmp_path):
    import pytest

    with pytest.raises(ValueError):
        build_ffmpeg_args(tmp_path / "a", tmp_path / "b.wav", "wav", sample_rate=12345)


def test_parse_progress():
    assert parse_progress("out_time_us=5000000\n", 10) == 50.0
    assert parse_progress("out_time_us=N/A", 10) is None
    assert parse_progress("speed=1x", 10) is None
    assert parse_progress("out_time_us=99000000", 10) == 100.0


def test_ytdlp_progress_percent():
    assert (
        progress_percent({"status": "downloading", "downloaded_bytes": 5, "total_bytes": 10}) == 50
    )
    assert progress_percent({"status": "downloading", "downloaded_bytes": 5}) is None
    assert progress_percent({"status": "finished"}) == 100


@needs_ffmpeg
def test_convert_cancel_leaves_no_part(wav_file, tmp_path):
    import pytest

    from spoti_dl.convert import convert
    from spoti_dl.jobs import Cancelled

    cancel = CancelToken()
    cancel.cancel()
    out = tmp_path / "out" / "x.wav"
    with pytest.raises(Cancelled):
        convert(wav_file, out, "wav", 16, cancel=cancel)
    assert not out.exists() and not list(out.parent.glob("*.part*"))


@needs_ffmpeg
def test_convert_reports_progress_and_rate(wav_file, tmp_path):
    from spoti_dl.convert import convert, probe

    seen: list[float] = []
    out = convert(wav_file, tmp_path / "x.wav", "wav", 24, sample_rate=48000, duration_s=1,
                  on_progress=seen.append)  # fmt: skip
    assert probe(out)["sample_rate"] == "48000"
    assert seen and seen[-1] <= 100
