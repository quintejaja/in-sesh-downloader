import asyncio
import json
import os
import threading
import time
from pathlib import Path

import pytest
from fakes import FakePipeline, make_track

from spoti_dl import server as srv
from spoti_dl.client import EngineClient


@pytest.fixture
def engine(tmp_path, monkeypatch):
    """Motor de verdad en un hilo, con pipeline y lectura de links falsos."""
    monkeypatch.chdir(tmp_path)  # que no lea el .env de verdad
    monkeypatch.setenv("SPOTI_OUT_DIR", str(tmp_path / "out"))
    fetched = {
        "https://www.youtube.com/watch?v=vid00000001": [make_track(1)],
        "https://www.youtube.com/playlist?list=PL123": [make_track(1), make_track(2)],
    }

    def fetch(link, cfg):
        if link not in fetched:
            raise srv.sources.YouTubeError("Ese video no existe")
        return fetched[link]

    gate = threading.Event()
    gate.set()
    eng = srv.Engine(
        state_dir=tmp_path / "state",
        idle_timeout=60,
        pipeline_factory=lambda opts: FakePipeline(opts, fail={"Tema 2"}, gate=gate),
        fetch=fetch,
        persist_settings=False,
    )
    eng.gate = gate
    ready = threading.Event()

    def run():
        async def main():
            await eng.start()
            ready.set()
            await eng.wait_closed()

        asyncio.run(main())

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    assert ready.wait(5)
    yield eng
    eng.stop()
    thread.join(5)


def client(eng) -> EngineClient:
    return EngineClient(eng.port, eng.token)


def wait_event(c: EngineClient, name: str, timeout: float = 5) -> dict:
    c.sock.settimeout(timeout)
    while True:
        e = c.next_event()
        if e.get("event") == name:
            return e


def test_state_file_written(engine):
    info = json.loads(engine.state_file.read_text())
    assert info["port"] == engine.port and info["token"] == engine.token
    assert info["protocol"] == srv.PROTOCOL


def test_bad_token_is_rejected(engine):
    with pytest.raises(RuntimeError, match="Token"):
        EngineClient(engine.port, "malo")


def test_resolve_and_download(engine):
    c = client(engine)
    res = c.request("resolve", links=["mirá https://youtu.be/vid00000001 y esto", "basura"])
    assert res["ok"] and res["warnings"] == []
    assert [t["key"] for t in res["tracks"]] == ["yt:vid00000001"]
    assert res["tracks"][0]["service"] == "youtube" and res["tracks"][0]["exists"] is None

    dl = c.request("download", tracks=["yt:vid00000001"], format="wav", bits=24,
                   sample_rate=48000)  # fmt: skip
    assert dl["ok"]
    done = wait_event(c, "track_done")
    assert done["job"] == dl["job"] and done["sample_rate"] == 48000 and done["bits"] == 24
    end = wait_event(c, "job_done")
    assert end == {"event": "job_done", "job": dl["job"], "ok": 1, "failed": 0, "cancelled": False}


def test_one_failure_does_not_stop_job(engine):
    c = client(engine)
    res = c.request("resolve", links=["https://www.youtube.com/playlist?list=PL123"])
    dl = c.request("download", tracks=[t["key"] for t in res["tracks"]])
    err = wait_event(c, "track_error")
    assert err["track"] == "yt:vid00000002" and "disponible" in err["message"]
    end = wait_event(c, "job_done")
    assert (end["ok"], end["failed"], end["job"]) == (1, 1, dl["job"])


def test_bad_links(engine):
    c = client(engine)
    res = c.request("resolve", links=["hola"])
    assert not res["ok"] and res["error"]["code"] == "bad_link"
    res = c.request("resolve", links=["https://youtu.be/zzzzzzzzzzz"])
    assert not res["ok"] and "no existe" in res["error"]["message"]


def test_download_unknown_track(engine):
    res = client(engine).request("download", tracks=["yt:nada"])
    assert res["error"]["code"] == "unknown_track"


def test_cancel(engine):
    engine.gate.clear()
    c = client(engine)
    c.request("resolve", links=["https://youtu.be/vid00000001"])
    dl = c.request("download", tracks=["yt:vid00000001"])
    assert c.request("cancel", job=dl["job"])["ok"]
    err = wait_event(c, "track_error")
    assert err["cancelled"]
    assert wait_event(c, "job_done")["cancelled"]


def test_settings(engine, tmp_path):
    c = client(engine)
    s = c.request("settings_get")["settings"]
    assert s["out_dir"] == str(tmp_path / "out")
    s = c.request("settings_set", settings={"format": "flac", "bits": 24})["settings"]
    assert (s["format"], s["bits"]) == ("flac", 24)
    bad = c.request("settings_set", settings={"out_dir": "relativa"})
    assert bad["error"]["code"] == "bad_settings"
    assert c.request("nada")["error"]["code"] == "bad_request"


def test_events_reach_all_clients(engine):
    a, b = client(engine), client(engine)
    a.request("resolve", links=["https://youtu.be/vid00000001"])
    a.request("download", tracks=["yt:vid00000001"])
    assert wait_event(b, "job_done")["ok"] == 1


def test_shutdown_removes_state(engine):
    assert client(engine).request("shutdown")["ok"]
    deadline = time.monotonic() + 5
    while engine.state_file.exists() and time.monotonic() < deadline:
        time.sleep(0.05)
    assert not engine.state_file.exists()


def test_idle_shutdown(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    eng = srv.Engine(state_dir=tmp_path, idle_timeout=0.2, persist_settings=False)

    async def main():
        await eng.start()
        await asyncio.wait_for(eng.wait_closed(), 5)

    asyncio.run(main())
    assert not eng.state_file.exists()


def test_prepare_environment_uses_engine_dir_and_bundled_ffmpeg(tmp_path, monkeypatch):
    bundled = tmp_path / "ffmpeg" / "bin"
    bundled.mkdir(parents=True)
    (bundled / "ffmpeg.exe").write_bytes(b"")
    monkeypatch.setattr(srv, "default_state_dir", lambda: tmp_path)
    monkeypatch.setenv("PATH", "C:\\otro")
    monkeypatch.chdir(tmp_path)
    srv.prepare_environment()
    assert Path.cwd() == srv.ENGINE_DIR
    assert os.environ["PATH"].split(os.pathsep)[0] == str(bundled)


def test_prepare_environment_without_bundled_ffmpeg(tmp_path, monkeypatch):
    monkeypatch.setattr(srv, "default_state_dir", lambda: tmp_path)
    monkeypatch.setenv("PATH", "C:\\otro")
    monkeypatch.chdir(tmp_path)
    srv.prepare_environment()
    assert os.environ["PATH"] == "C:\\otro"


def test_restarts_after_update_with_client_connected(engine):
    """Tras actualizar, el motor se cierra aunque el plugin siga conectado (él lo reabre)."""
    c = client(engine)
    engine.quit_when_idle = True
    c.sock.settimeout(5)
    with pytest.raises((ConnectionError, OSError, ValueError)):
        while True:
            c.next_event()
