"""Configuración: .env + variables de entorno + defaults.

El menú guarda los cambios con `save_setting`.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import find_dotenv, load_dotenv, set_key

from . import APP_NAME


def env_path() -> Path:
    found = find_dotenv(usecwd=True)
    return Path(found) if found else Path.cwd() / ".env"


def _int(name: str, default: int, allowed: range | tuple[int, ...]) -> int:
    try:
        value = int(os.getenv(name, "").strip() or default)
    except ValueError:
        return default
    return value if value in allowed else default


@dataclass
class Config:
    spotify_client_id: str
    spotify_client_secret: str
    out_dir: Path
    ytm_cookies: Path | None
    fmt: str = "wav"
    bits: int = 16
    jobs: int = 3
    mode: str = "spotify"  # último modo elegido en el menú: spotify | youtube | soundcloud

    @property
    def has_spotify_api(self) -> bool:
        return bool(self.spotify_client_id and self.spotify_client_secret)


def load_config() -> Config:
    load_dotenv(env_path(), override=True)
    cookies = os.getenv("YTM_COOKIES", "").strip()
    fmt = os.getenv("SPOTI_FORMAT", "wav").strip().lower()
    mode = os.getenv("SPOTI_MODE", "spotify").strip().lower()
    return Config(
        spotify_client_id=os.getenv("SPOTIFY_CLIENT_ID", "").strip(),
        spotify_client_secret=os.getenv("SPOTIFY_CLIENT_SECRET", "").strip(),
        out_dir=Path(os.getenv("SPOTI_OUT_DIR", "downloads").strip() or "downloads"),
        ytm_cookies=Path(cookies) if cookies else None,
        fmt=fmt if fmt in ("wav", "flac") else "wav",
        bits=_int("SPOTI_BITS", 16, (16, 24)),
        jobs=_int("SPOTI_JOBS", 3, range(1, 9)),
        mode=mode if mode in ("spotify", "youtube", "soundcloud") else "spotify",
    )


def save_setting(key: str, value: str) -> None:
    path = env_path()
    path.touch(exist_ok=True)
    set_key(str(path), key, value, quote_mode="never")
    os.environ[key] = value


def server_out_dir(cfg: Config) -> Path:
    """Carpeta de descargas para el plugin: tiene que ser absoluta (el motor no corre desde la
    carpeta del proyecto). Si el .env tiene una relativa, se usa `Música\\in-sesh-downloader`."""
    return cfg.out_dir if cfg.out_dir.is_absolute() else Path.home() / "Music" / APP_NAME
