"""Motor para el plugin: servidor local (solo 127.0.0.1, con token) que habla el protocolo de
`docs/PROTOCOLO_MOTOR.md`. Arranca con `python -m spoti_dl serve`.

Una línea JSON por mensaje. Los comandos lentos (leer links, bajar) corren en hilos; los
eventos se mandan a todos los clientes que pasaron el `hello`.
"""

from __future__ import annotations

import asyncio
import contextlib
import itertools
import json
import os
import secrets
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import APP_NAME, __version__, naming, sources
from .config import Config, load_config, save_setting, server_out_dir
from .convert import SAMPLE_RATES
from .jobs import CancelToken, Event, dedupe, run_job, track_key
from .links import find_all
from .models import Track

PROTOCOL = 1
HOST = "127.0.0.1"
IDLE_TIMEOUT_S = 600
ENGINE_DIR = Path(__file__).resolve().parents[2]  # carpeta engine/ (pyproject.toml)
MAX_LINE = 4 * 1024 * 1024


class RequestError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code, self.message = code, message


def default_state_dir() -> Path:
    base = os.getenv("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(base) / APP_NAME


def track_json(track: Track, out_dir: Path, fmt: str) -> dict[str, Any]:
    exists = next((p for p in naming.candidate_paths(out_dir, track, fmt) if p.exists()), None)
    return {
        "key": track_key(track),
        "service": sources.service_of(track),
        "title": track.title,
        "artists": track.artists,
        "album": track.album,
        "year": track.year,
        "track_no": track.track_no,
        "duration_s": round(track.duration_s),
        "cover_url": track.cover_url,
        "source": track.source,
        "exists": str(exists) if exists else None,
    }


class Engine:
    """Estado del motor. `pipeline_factory(opts)` y `fetch(link, cfg)` se cambian en los tests."""

    def __init__(
        self,
        state_dir: Path | None = None,
        idle_timeout: float = IDLE_TIMEOUT_S,
        pipeline_factory: Callable | None = None,
        fetch: Callable[[str, Config], list[Track]] = sources.fetch,
        persist_settings: bool = True,
    ) -> None:
        self.state_dir = state_dir or default_state_dir()
        self.idle_timeout = idle_timeout
        self.pipeline_factory = pipeline_factory
        self.fetch = fetch
        self.persist_settings = persist_settings
        self.token = secrets.token_urlsafe(24)
        self.cfg = load_config()
        self.out_dir = server_out_dir(self.cfg)
        self.tracks: dict[str, Track] = {}  # todo lo que pasó por `resolve`
        self.jobs: dict[str, CancelToken] = {}
        self.clients: set[asyncio.StreamWriter] = set()
        self.job_ids = itertools.count(1)
        self.idle_since = time.monotonic()
        self.quit_when_idle = False
        self.lock = threading.Lock()
        self.loop: asyncio.AbstractEventLoop | None = None
        self.server: asyncio.Server | None = None
        self.stopped: asyncio.Event | None = None
        self.port = 0

    # ---- ciclo de vida -------------------------------------------------------------------
    async def start(self) -> int:
        self.loop = asyncio.get_running_loop()
        self.stopped = asyncio.Event()
        self.server = await asyncio.start_server(self._client, HOST, 0, limit=MAX_LINE)
        self.port = self.server.sockets[0].getsockname()[1]
        self._write_state()
        self.loop.create_task(self._watch_idle())
        return self.port

    async def wait_closed(self) -> None:
        assert self.stopped is not None
        await self.stopped.wait()
        self.server.close()
        for w in list(self.clients):
            w.close()
        with contextlib.suppress(Exception):
            await self.server.wait_closed()
        self._remove_state()

    def stop(self) -> None:
        for token in self.jobs.values():
            token.cancel()
        if self.loop and self.stopped and not self.loop.is_closed():
            self.loop.call_soon_threadsafe(self.stopped.set)

    @property
    def state_file(self) -> Path:
        return self.state_dir / "engine.json"

    def ready_info(self) -> dict[str, Any]:
        return {"port": self.port, "token": self.token, "pid": os.getpid(), "protocol": PROTOCOL}

    def _write_state(self) -> None:
        self.state_dir.mkdir(parents=True, exist_ok=True)
        tmp = self.state_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.ready_info()), encoding="utf-8")
        tmp.replace(self.state_file)

    def _remove_state(self) -> None:
        with contextlib.suppress(OSError, ValueError):
            if json.loads(self.state_file.read_text(encoding="utf-8")).get("pid") == os.getpid():
                self.state_file.unlink()

    async def _watch_idle(self) -> None:
        while not self.stopped.is_set():
            await asyncio.sleep(min(1.0, self.idle_timeout / 4))
            if self.quit_when_idle and not self.jobs:  # recién actualizado: el plugin lo reabre
                self.stop()
                return
            if self.clients or self.jobs:
                self.idle_since = time.monotonic()
            elif time.monotonic() - self.idle_since >= self.idle_timeout:
                self.stop()
                return

    # ---- red -----------------------------------------------------------------------------
    def emit(self, event: Event) -> None:
        """Manda un evento a todos los clientes. Se puede llamar desde cualquier hilo."""
        line = (json.dumps(event, ensure_ascii=False) + "\n").encode()
        if self.loop and not self.loop.is_closed():
            with contextlib.suppress(RuntimeError):  # el loop se cerró justo ahora
                self.loop.call_soon_threadsafe(self._send_all, line)

    def _send_all(self, line: bytes) -> None:
        for w in list(self.clients):
            if w.is_closing():
                self.clients.discard(w)
            else:
                w.write(line)

    async def _client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        authed = False
        try:
            while line := await reader.readline():
                try:
                    msg = json.loads(line)
                    if not isinstance(msg, dict):
                        raise ValueError
                except ValueError:
                    await self._reply(writer, None, error=("bad_request", "Mensaje inválido"))
                    continue
                rid, cmd = msg.get("id"), msg.get("cmd")
                if not authed:
                    if cmd != "hello" or not secrets.compare_digest(
                        str(msg.get("token", "")), self.token
                    ):
                        await self._reply(writer, rid, error=("unauthorized", "Token inválido"))
                        break
                    authed = True
                    self.clients.add(writer)
                    await self._reply(
                        writer, rid, {"protocol": PROTOCOL, "engine_version": __version__}
                    )
                    continue
                try:
                    data = await self._dispatch(cmd, msg)
                except RequestError as e:
                    await self._reply(writer, rid, error=(e.code, e.message))
                except Exception as e:  # noqa: BLE001  — el motor no se cae por un pedido
                    await self._reply(writer, rid, error=("internal", f"Error interno: {e}"))
                else:
                    await self._reply(writer, rid, data or {})
        except (ConnectionError, asyncio.IncompleteReadError, ValueError):
            pass
        finally:
            self.clients.discard(writer)
            writer.close()

    async def _reply(self, writer, rid, data: dict | None = None, error=None) -> None:
        msg: dict[str, Any] = {"id": rid, "ok": error is None}
        if error:
            msg["error"] = {"code": error[0], "message": error[1]}
        else:
            msg.update(data or {})
        writer.write((json.dumps(msg, ensure_ascii=False) + "\n").encode())
        await writer.drain()

    async def _dispatch(self, cmd: str, msg: dict) -> dict | None:
        handler = {
            "ping": lambda m: None,
            "resolve": self._resolve,
            "download": self._download,
            "cancel": self._cancel,
            "settings_get": lambda m: {"settings": self.settings()},
            "settings_set": self._settings_set,
            "update": self._update,
            "shutdown": self._shutdown,
        }.get(cmd)
        if handler is None:
            raise RequestError("bad_request", f"Comando desconocido: {cmd}")
        if cmd == "resolve":  # lee de internet: en un hilo, para no frenar a los demás
            return await asyncio.get_running_loop().run_in_executor(None, handler, msg)
        return handler(msg)

    # ---- comandos ------------------------------------------------------------------------
    def settings(self) -> dict[str, Any]:
        return {
            "out_dir": str(self.out_dir),
            "format": self.cfg.fmt,
            "bits": self.cfg.bits,
            "jobs": self.cfg.jobs,
            "has_spotify_api": self.cfg.has_spotify_api,
        }

    def _settings_set(self, msg: dict) -> dict:
        new = msg.get("settings") or {}
        if not isinstance(new, dict):
            raise RequestError("bad_request", "settings tiene que ser un objeto")
        changes: dict[str, str] = {}
        if "out_dir" in new:
            path = Path(str(new["out_dir"])).expanduser()
            if not path.is_absolute():
                raise RequestError("bad_settings", "La carpeta tiene que ser una ruta completa")
            self.out_dir = self.cfg.out_dir = path
            changes["SPOTI_OUT_DIR"] = str(path)
        if "format" in new:
            self.cfg.fmt = _choice(new["format"], ("wav", "flac"), "Formato")
            changes["SPOTI_FORMAT"] = self.cfg.fmt
        if "bits" in new:
            self.cfg.bits = _choice(new["bits"], (16, 24), "Bits")
            changes["SPOTI_BITS"] = str(self.cfg.bits)
        if "jobs" in new:
            self.cfg.jobs = _choice(new["jobs"], tuple(range(1, 9)), "Descargas a la vez")
            changes["SPOTI_JOBS"] = str(self.cfg.jobs)
        if self.persist_settings:
            for key, value in changes.items():
                save_setting(key, value)
        return {"settings": self.settings()}

    def _resolve(self, msg: dict) -> dict:
        texts = msg.get("links") or []
        if isinstance(texts, str):
            texts = [texts]
        links = find_all("\n".join(map(str, texts)))
        if not links:
            raise RequestError("bad_link", "No encontré links de Spotify, YouTube ni SoundCloud")
        found: list[Track] = []
        warnings: list[str] = []
        for link in links:
            try:
                found += self.fetch(link, self.cfg)
            except sources.LINK_ERRORS as e:
                warnings.append(f"{link}: {e}")
            except Exception as e:  # noqa: BLE001  — un link roto no corta los demás
                warnings.append(f"{link}: {str(e).splitlines()[0] if str(e) else e!r}")
        tracks = dedupe(found)
        with self.lock:
            for t in tracks:
                self.tracks[track_key(t)] = t
        if not tracks and warnings:
            raise RequestError("bad_link", warnings[0])
        return {
            "tracks": [track_json(t, self.out_dir, self.cfg.fmt) for t in tracks],
            "warnings": warnings,
        }

    def _download(self, msg: dict) -> dict:
        keys = msg.get("tracks") or []
        with self.lock:
            missing = [k for k in keys if k not in self.tracks]
            tracks = [self.tracks[k] for k in keys if k in self.tracks]
        if missing or not tracks:
            raise RequestError("unknown_track", "Esos temas no están: volvé a pegar el link")
        fmt = _choice(msg.get("format") or self.cfg.fmt, ("wav", "flac"), "Formato")
        bits = _choice(msg.get("bits") or self.cfg.bits, (16, 24), "Bits")
        rate = msg.get("sample_rate")
        if rate is not None:
            rate = _choice(rate, SAMPLE_RATES, "Sample rate")
        out_dir = Path(msg["out_dir"]) if msg.get("out_dir") else self.out_dir
        if not out_dir.is_absolute():
            raise RequestError("bad_settings", "La carpeta tiene que ser una ruta completa")

        from .pipeline import Options

        opts = Options(
            out_dir=out_dir,
            fmt=fmt,
            bits=bits,
            cookies=self.cfg.ytm_cookies,
            skip_existing=bool(msg.get("skip_existing", True)),
            sample_rate=rate,
        )
        job = f"j{next(self.job_ids)}"
        cancel = self.jobs[job] = CancelToken()
        threading.Thread(
            target=self._run_download, args=(job, tracks, opts, cancel), daemon=True
        ).start()
        return {"job": job}

    def _run_download(self, job: str, tracks: list[Track], opts, cancel: CancelToken) -> None:
        def send(event: Event) -> None:
            if event["event"] in ("progress", "track_done", "track_error"):
                self.emit({**event, "job": job})

        ok = failed = 0
        try:
            if self.pipeline_factory is None:
                from .pipeline import Pipeline

                self.pipeline_factory = Pipeline
            pipe = self.pipeline_factory(opts)
            results = run_job(pipe, tracks, self.cfg.jobs, send, cancel)
            ok = sum(1 for r in results if not r.error)
            failed = len(results) - ok
        except Exception as e:  # noqa: BLE001
            failed = len(tracks)
            self.emit({"event": "log", "level": "error", "message": f"{job}: {e}"})
        finally:
            self.jobs.pop(job, None)
            self.emit(
                {"event": "job_done", "job": job, "ok": ok, "failed": failed,
                 "cancelled": cancel.cancelled}
            )  # fmt: skip

    def _cancel(self, msg: dict) -> None:
        token = self.jobs.get(str(msg.get("job")))
        if token is None:
            raise RequestError("unknown_job", "Ese trabajo ya terminó")
        token.cancel()

    def _update(self, _msg: dict) -> dict:
        job = f"j{next(self.job_ids)}"
        threading.Thread(target=self._run_update, args=(job,), daemon=True).start()
        return {"job": job}

    def _run_update(self, job: str) -> None:
        uv = os.getenv("UV") or shutil.which("uv")
        ok = False
        if not uv:
            self.emit({"event": "log", "level": "error", "message": "No encontré uv"})
        else:
            steps = [
                [uv, "lock", "--upgrade-package", "yt-dlp", "--upgrade-package", "ytmusicapi"],
                # --inexact: en desarrollo no borra pytest ni ruff
                [uv, "sync", "--no-dev", "--inexact"],
            ]
            ok = True
            for i, step in enumerate(steps):
                self.emit({"event": "progress", "job": job, "track": None, "stage": "update",
                           "percent": i * 100 / len(steps)})  # fmt: skip
                proc = subprocess.run(
                    step, cwd=ENGINE_DIR, capture_output=True, text=True,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )  # fmt: skip
                if proc.returncode != 0:
                    ok = False
                    self.emit({"event": "log", "level": "error",
                               "message": (proc.stderr or proc.stdout).strip()[-500:]})  # fmt: skip
                    break
        if ok:  # el código nuevo se carga al reiniciar: el plugin lo vuelve a abrir solo
            self.quit_when_idle = True
        self.emit({"event": "job_done", "job": job, "ok": int(ok), "failed": int(not ok),
                   "cancelled": False, "restart": ok})  # fmt: skip

    def _shutdown(self, _msg: dict) -> None:
        if self.jobs:
            raise RequestError("busy", "Hay descargas en curso")
        self.stop()


def _choice(value, allowed: tuple, name: str):
    for option in allowed:
        if str(value).lower() == str(option):
            return option
    raise RequestError("bad_settings", f"{name} no válido: {value}")


def prepare_environment() -> None:
    """El plugin arranca el motor desde la carpeta de FL: usar el `.env` del motor y el ffmpeg
    que deja el instalador (`%LOCALAPPDATA%\\in-sesh-downloader\\ffmpeg\\bin`), si está."""
    os.chdir(ENGINE_DIR)
    bundled = default_state_dir() / "ffmpeg" / "bin"
    if (bundled / "ffmpeg.exe").exists():
        os.environ["PATH"] = f"{bundled}{os.pathsep}{os.environ.get('PATH', '')}"


def serve(state_dir: Path | None = None, idle_timeout: float = IDLE_TIMEOUT_S) -> None:
    """Arranca el motor y bloquea hasta que se cierra (por `shutdown` o por inactividad)."""
    prepare_environment()

    async def main() -> None:
        engine = Engine(state_dir=state_dir, idle_timeout=idle_timeout)
        await engine.start()
        if sys.stdout is not None:  # el plugin lo arranca sin consola (lee engine.json)
            print(json.dumps({"event": "ready", **engine.ready_info()}), flush=True)
        await engine.wait_closed()

    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(main())
