"""Leer un link de cualquier servicio → temas. Sin consola (la usan `cli` y `server`)."""

from __future__ import annotations

from . import soundcloud, spotify, youtube
from .config import Config
from .links import detect
from .models import Track
from .soundcloud import SoundCloudError
from .spotify import SpotifyError
from .youtube import YouTubeError

LINK_ERRORS = (SpotifyError, YouTubeError, SoundCloudError)

KIND_ES = {"track": "tema", "video": "video", "album": "álbum", "playlist": "playlist",
           "set": "set", "short": "link"}  # fmt: skip
SERVICE_NAME = {"spotify": "Spotify", "youtube": "YouTube", "soundcloud": "SoundCloud"}


def describe(raw: str) -> tuple[str, str]:
    """(servicio, "YouTube playlist PLxxx") para mostrar mientras se lee. Levanta los errores
    de link (no es de ningún servicio, perfil de SoundCloud, etc.)."""
    service = detect(raw)
    if service == "soundcloud":
        link = soundcloud.parse_url(raw)
    elif service == "youtube":
        link = youtube.parse_url(raw)
    elif service == "spotify":
        link = spotify.parse_url(raw)
    else:
        raise SpotifyError(f"No es un link de Spotify, YouTube ni SoundCloud: {raw}")
    return service, f"{SERVICE_NAME[service]} {KIND_ES[link.kind]} {link.id}"


def fetch(raw: str, cfg: Config) -> list[Track]:
    """Temas de un link, con la lógica de su servicio."""
    service = detect(raw)
    if service == "soundcloud":
        return soundcloud.fetch_tracks(soundcloud.parse_url(raw), cfg.jobs)
    if service == "youtube":
        return youtube.fetch_tracks(youtube.parse_url(raw))
    if service == "spotify":
        return spotify.fetch_tracks(spotify.parse_url(raw), cfg)
    raise SpotifyError(f"No es un link de Spotify, YouTube ni SoundCloud: {raw}")


def service_of(track: Track) -> str:
    if track.soundcloud_url:
        return "soundcloud"
    if track.youtube_id:
        return "youtube"
    return "spotify"
