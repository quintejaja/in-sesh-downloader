"""Nombres de archivo y carpetas seguros para Windows + decisión suelto/carpeta. Sin red.

Reglas de ubicación (`plan_paths`):
- Tema que vino de un link de **álbum** → `Artista/Álbum (Año)/NN - Título.ext`.
- Tema de **playlist o link suelto** → `Artista - Título.ext` directo en la carpeta de salida,
  SALVO que en el mismo lote haya 2+ temas del mismo álbum, o que la carpeta de ese álbum
  ya exista (porque se bajó antes): en ese caso va a la carpeta del álbum.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from collections.abc import Callable
from pathlib import Path

from .models import Track

_INVALID = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}  # fmt: skip
MAX_COMPONENT = 120


def safe_name(text: str, fallback: str = "Unknown") -> str:
    """Limpia un componente de path: sin caracteres inválidos, sin punto/espacio final."""
    text = unicodedata.normalize("NFC", text)
    text = _INVALID.sub("_", text)
    text = re.sub(r"\s+", " ", text).strip().rstrip(". ")
    if not text:
        return fallback
    if text.split(".")[0].upper() in _RESERVED:
        text = f"_{text}"
    if len(text) > MAX_COMPONENT:
        text = text[:MAX_COMPONENT].rstrip(". ")
    return text


def album_dir(track: Track) -> Path:
    """Artista/Álbum (Año)"""
    album = track.album or "Singles"
    if track.year:
        album = f"{album} ({track.year[:4]})"
    return Path(safe_name(track.main_artist, "Unknown Artist")) / safe_name(album, "Unknown Album")


def track_filename(track: Track, ext: str) -> str:
    """NN - Título.ext (con prefijo de disco si el álbum tiene más de uno)."""
    prefix = ""
    if track.track_no:
        prefix = f"{track.track_no:02d} - "
        if track.disc_total > 1:
            prefix = f"{track.disc_no}-{prefix}"
    return f"{safe_name(prefix + track.title, 'Untitled')}.{ext.lstrip('.')}"


def loose_filename(track: Track, ext: str) -> str:
    """Artista - Título.ext (para temas sueltos, sin carpeta)."""
    return f"{safe_name(f'{track.artist} - {track.title}', 'Untitled')}.{ext.lstrip('.')}"


def track_path(out_dir: Path, track: Track, ext: str) -> Path:
    """Ruta dentro de la carpeta del álbum."""
    return out_dir / album_dir(track) / track_filename(track, ext)


def loose_path(out_dir: Path, track: Track, ext: str) -> Path:
    return out_dir / loose_filename(track, ext)


def candidate_paths(out_dir: Path, track: Track, ext: str) -> list[Path]:
    """Dónde podría estar ya bajado este tema (para --skip-existing antes de decidir)."""
    paths = [loose_path(out_dir, track, ext)]
    if track.album:
        paths.append(track_path(out_dir, track, ext))
    return paths


def plan_paths(
    out_dir: Path,
    tracks: list[Track],
    ext: str,
    dir_exists: Callable[[Path], bool] = Path.is_dir,
) -> list[Path]:
    """Decide la ruta final de cada tema del lote (mismo orden que `tracks`)."""
    groups = Counter(album_dir(t) for t in tracks if t.album and t.source != "album")
    paths: list[Path] = []
    for t in tracks:
        in_album = t.source == "album" or (
            bool(t.album) and (groups[album_dir(t)] >= 2 or dir_exists(out_dir / album_dir(t)))
        )
        paths.append(track_path(out_dir, t, ext) if in_album else loose_path(out_dir, t, ext))
    return paths
