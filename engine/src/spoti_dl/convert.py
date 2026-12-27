"""Conversión con ffmpeg a WAV (PCM) o FLAC.

El sample rate de origen se mantiene, salvo que se pida otro (`sample_rate`, p. ej. el del
proyecto de FL Studio). Cambiarlo no agrega calidad: es solo para que encaje en el DAW.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Literal

Format = Literal["wav", "flac"]
SAMPLE_RATES = (44100, 48000, 88200, 96000)

FFMPEG_HINT = "Instalá ffmpeg y agregalo al PATH (Windows: `winget install Gyan.FFmpeg`)."


class ConvertError(Exception):
    pass


def require_ffmpeg() -> None:
    missing = [b for b in ("ffmpeg", "ffprobe") if not shutil.which(b)]
    if missing:
        raise ConvertError(f"No se encontró {', '.join(missing)}. {FFMPEG_HINT}")


def build_ffmpeg_args(
    src: Path,
    dst: Path,
    fmt: Format,
    bits: int = 16,
    metadata: dict[str, str] | None = None,
    sample_rate: int | None = None,
    progress: bool = False,
) -> list[str]:
    """Arma el comando. Puro, para poder testearlo sin ffmpeg."""
    if bits not in (16, 24):
        raise ValueError("bits debe ser 16 o 24")
    if sample_rate is not None and sample_rate not in SAMPLE_RATES:
        raise ValueError(f"sample rate no soportado: {sample_rate}")
    args = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y"]
    if progress:  # líneas "out_time_us=..." por stdout, para el porcentaje
        args += ["-nostats", "-progress", "pipe:1"]
    args += ["-i", str(src), "-map", "0:a:0", "-vn", "-map_metadata", "-1"]
    if sample_rate:
        args += ["-ar", str(sample_rate)]
    if fmt == "wav":
        args += ["-c:a", "pcm_s16le" if bits == 16 else "pcm_s24le"]
    elif fmt == "flac":
        args += ["-c:a", "flac", "-compression_level", "8"]
        args += (
            ["-sample_fmt", "s16"]
            if bits == 16
            else ["-sample_fmt", "s32", "-bits_per_raw_sample", "24"]
        )
    else:
        raise ValueError(f"Formato no soportado: {fmt}")
    # En WAV, ffmpeg escribe estos campos como chunk RIFF LIST/INFO (lo lee Winamp y el Explorador).
    for key, value in (metadata or {}).items():
        if value:
            args += ["-metadata", f"{key}={value}"]
    args.append(str(dst))
    return args


def parse_progress(line: str, duration_s: float) -> float | None:
    """Línea de `-progress` → porcentaje (0-100), o None si no es una línea de tiempo."""
    key, _, value = line.strip().partition("=")
    if key != "out_time_us" or duration_s <= 0:
        return None
    try:
        done_s = int(value) / 1_000_000
    except ValueError:
        return None
    return max(0.0, min(100.0, done_s * 100 / duration_s))


def convert(
    src: Path,
    dst: Path,
    fmt: Format,
    bits: int = 16,
    metadata: dict[str, str] | None = None,
    sample_rate: int | None = None,
    duration_s: float = 0.0,
    on_progress: Callable[[float], None] | None = None,
    cancel=None,
) -> Path:
    """Convierte a `dst` pasando por `*.part.<ext>`. `cancel` (CancelToken) corta ffmpeg y
    borra el archivo a medias."""
    require_ffmpeg()
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.stem + ".part" + dst.suffix)
    args = build_ffmpeg_args(src, tmp, fmt, bits, metadata, sample_rate, progress=True)
    proc = subprocess.Popen(
        args,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    stderr: list[str] = []
    reader = threading.Thread(target=lambda: stderr.extend(proc.stderr), daemon=True)
    reader.start()
    try:
        for line in proc.stdout:
            if cancel is not None and cancel.cancelled:
                proc.kill()
                break
            if on_progress and (pct := parse_progress(line, duration_s)) is not None:
                on_progress(pct)
        proc.wait()
        reader.join(timeout=5)
        if cancel is not None and cancel.cancelled:
            tmp.unlink(missing_ok=True)
            cancel.check()
        if proc.returncode != 0:
            tmp.unlink(missing_ok=True)
            raise ConvertError("".join(stderr).strip() or "ffmpeg falló")
    except BaseException:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        tmp.unlink(missing_ok=True)
        raise
    tmp.replace(dst)
    return dst


def probe(path: Path) -> dict:
    """Info del primer stream de audio (codec, sample_rate, bit_rate...)."""
    require_ffmpeg()
    proc = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries",
         "stream=codec_name,sample_rate,channels,bit_rate,bits_per_sample,bits_per_raw_sample",
         "-of", "json", str(path)],
        capture_output=True, text=True,
    )  # fmt: skip
    if proc.returncode != 0:
        raise ConvertError(proc.stderr.strip())
    streams = json.loads(proc.stdout).get("streams", [])
    return streams[0] if streams else {}
