"""Cliente de prueba del motor (hace lo mismo que va a hacer el plugin).

    uv run python -m spoti_dl.client "<link>" [--format wav] [--bits 24] [--sample-rate 48000]

Si no hay un motor andando, lo arranca. Lee los temas, los baja todos y muestra el progreso.
"""

from __future__ import annotations

import argparse
import json
import socket
import subprocess
import sys
import time
from pathlib import Path

from .server import PROTOCOL, default_state_dir


class EngineClient:
    def __init__(self, port: int, token: str) -> None:
        self.sock = socket.create_connection(("127.0.0.1", port), timeout=600)
        self.file = self.sock.makefile("rwb")
        self.ids = 0
        self.events: list[dict] = []
        hello = self.request("hello", token=token, client="test", version="0")
        if not hello.get("ok"):
            raise RuntimeError(hello["error"]["message"])

    def send(self, cmd: str, **fields) -> int:
        self.ids += 1
        line = json.dumps({"id": self.ids, "cmd": cmd, **fields}) + "\n"
        self.file.write(line.encode())
        self.file.flush()
        return self.ids

    def read(self) -> dict:
        line = self.file.readline()
        if not line:
            raise ConnectionError("El motor cerró la conexión")
        return json.loads(line)

    def request(self, cmd: str, **fields) -> dict:
        """Manda un pedido y espera su respuesta; los eventos del medio quedan en `events`."""
        rid = self.send(cmd, **fields)
        while True:
            msg = self.read()
            if msg.get("id") == rid:
                return msg
            self.events.append(msg)

    def next_event(self) -> dict:
        return self.events.pop(0) if self.events else self.read()

    def close(self) -> None:
        self.file.close()
        self.sock.close()


def _alive(pid: int) -> bool:
    try:
        out = subprocess.run(
            ["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True
        ).stdout
    except OSError:
        return False
    return str(pid) in out


def connect(state_dir: Path | None = None) -> EngineClient:
    state = (state_dir or default_state_dir()) / "engine.json"
    try:
        info = json.loads(state.read_text(encoding="utf-8"))
        if info.get("protocol") == PROTOCOL and _alive(int(info["pid"])):
            return EngineClient(info["port"], info["token"])
    except (OSError, ValueError, KeyError, ConnectionError):
        pass
    proc = subprocess.Popen(
        [sys.executable, "-m", "spoti_dl", "serve"],
        stdout=subprocess.PIPE,
        text=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        line = proc.stdout.readline()
        if not line:
            break
        msg = json.loads(line)
        if msg.get("event") == "ready":
            return EngineClient(msg["port"], msg["token"])
    raise RuntimeError("El motor no arrancó")


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(prog="python -m spoti_dl.client")
    ap.add_argument("links", nargs="+")
    ap.add_argument("--format", choices=["wav", "flac"])
    ap.add_argument("--bits", type=int, choices=[16, 24])
    ap.add_argument("--sample-rate", type=int)
    ap.add_argument("--out", help="Carpeta de destino (default: la de ajustes)")
    ap.add_argument("--shutdown", action="store_true", help="Cerrar el motor al terminar")
    ap.add_argument("--list", action="store_true", help="Solo mostrar los temas, sin bajar")
    args = ap.parse_args(argv)

    client = connect()
    res = client.request("resolve", links=args.links)
    if not res["ok"]:
        print("✗", res["error"]["message"])
        return 1
    for w in res["warnings"]:
        print("!", w)
    for t in res["tracks"]:
        mark = " (ya está)" if t["exists"] else ""
        print(f"- {', '.join(t['artists'])} - {t['title']}{mark}")
    if args.list:
        return 0

    keys = [t["key"] for t in res["tracks"]]
    dl = client.request(
        "download",
        tracks=keys,
        format=args.format,
        bits=args.bits,
        sample_rate=args.sample_rate,
        out_dir=str(Path(args.out).resolve()) if args.out else None,
    )
    if not dl["ok"]:
        print("✗", dl["error"]["message"])
        return 1
    job = dl["job"]
    last: dict[str, str] = {}
    while True:
        e = client.next_event()
        if e.get("job") != job:
            continue
        if e["event"] == "progress":
            pct = "" if e["percent"] is None else f" {e['percent']:.0f}%"
            text = f"{e['stage']}{pct}"
            if last.get(e["track"]) != text:
                last[e["track"]] = text
                print(f"  {e['track']}: {text}")
        elif e["event"] == "track_done":
            print(f"✓ {e['path']}")
        elif e["event"] == "track_error":
            print(f"✗ {e['track']}: {e['message']}")
        elif e["event"] == "job_done":
            print(f"Listo: {e['ok']} bien, {e['failed']} con error")
            if args.shutdown:
                client.request("shutdown")
            return 0 if not e["failed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
