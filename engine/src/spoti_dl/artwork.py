"""Portada: descarga con cache por URL. Se embebe en cada archivo, sin imágenes sueltas.

Las miniaturas de video (16:9) se recortan al centro en cuadrado con ffmpeg, que ya es
requisito del programa.
"""

from __future__ import annotations

import subprocess
import threading

import requests

# Miniaturas de YouTube de mejor a peor. hqdefault es 4:3 con franjas negras arriba y abajo.
_THUMB_NAMES = ("maxresdefault.jpg", "hq720.jpg", "sddefault.jpg", "hqdefault.jpg")


def thumb_fallbacks(url: str) -> list[str]:
    """maxresdefault no existe en todos los videos (ni 1080 en todas las tapas de SoundCloud):
    probar los siguientes tamaños."""
    if "sndcdn.com" in url and url.endswith("-t1080x1080.jpg"):
        return [url, url.replace("-t1080x1080.jpg", "-t500x500.jpg")]
    for i, name in enumerate(_THUMB_NAMES):
        if url.endswith("/" + name):
            base = url[: -len(name)]
            return [base + n for n in _THUMB_NAMES[i:]]
    return [url]


def square_crop_args() -> list[str]:
    """Filtro ffmpeg: cuadrado centrado. En 4:3 (hqdefault, con franjas) usa 3/4 del alto,
    que es justo la zona con imagen de un video 16:9."""
    side = r"if(lt(abs(iw/ih-4/3)\,0.02)\,ih*3/4\,min(iw\,ih))"
    return ["-vf", f"crop={side}:{side}", "-q:v", "2"]


def square(data: bytes) -> bytes:
    """Recorta una imagen en cuadrado. Si ffmpeg falla, devuelve la original."""
    try:
        proc = subprocess.run(
            ["ffmpeg", "-v", "error", "-i", "pipe:0", *square_crop_args(),
             "-frames:v", "1", "-f", "image2", "-c:v", "mjpeg", "pipe:1"],
            input=data, capture_output=True, timeout=30, check=False,
        )  # fmt: skip
    except (OSError, subprocess.TimeoutExpired):
        return data
    return proc.stdout if proc.returncode == 0 and proc.stdout else data


class ArtworkCache:
    """Thread-safe: varios temas del mismo álbum bajan la portada una sola vez."""

    def __init__(self) -> None:
        self._cache: dict[str, bytes | None] = {}
        self._lock = threading.Lock()

    def get(self, url: str) -> bytes | None:
        if not url:
            return None
        with self._lock:
            if url in self._cache:
                return self._cache[url]
        try:
            r = requests.get(url, timeout=20)
            r.raise_for_status()
            data: bytes | None = r.content
        except requests.RequestException:
            data = None
        with self._lock:
            self._cache[url] = data
        return data

    def cover(self, url: str, is_thumb: bool = False) -> bytes | None:
        """Portada lista para embeber: si es miniatura de video, la mejor disponible y cuadrada."""
        if not is_thumb:
            return next((d for u in thumb_fallbacks(url) if (d := self.get(u))), None)
        key = "square:" + url
        with self._lock:
            if key in self._cache:
                return self._cache[key]
        data = next((d for u in thumb_fallbacks(url) if (d := self.get(u))), None)
        result = square(data) if data else None
        with self._lock:
            self._cache[key] = result
        return result


def mime_of(data: bytes) -> str:
    return "image/png" if data[:8] == b"\x89PNG\r\n\x1a\n" else "image/jpeg"
