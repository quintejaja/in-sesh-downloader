"""Tipos de datos compartidos entre módulos. Sin I/O."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path


class LinkKind(StrEnum):
    TRACK = "track"
    ALBUM = "album"
    PLAYLIST = "playlist"


@dataclass(frozen=True)
class SpotifyLink:
    kind: LinkKind
    id: str

    @property
    def url(self) -> str:
        return f"https://open.spotify.com/{self.kind}/{self.id}"


@dataclass
class Track:
    title: str
    artists: list[str]
    album: str
    duration_ms: int
    album_artist: str = ""
    track_no: int = 0
    track_total: int = 0
    disc_no: int = 1
    disc_total: int = 1
    year: str = ""
    isrc: str = ""
    genres: list[str] = field(default_factory=list)
    cover_url: str = ""
    spotify_id: str = ""
    source: str = "track"  # de qué tipo de link vino: track | album | playlist
    youtube_id: str = ""  # link de YouTube: se baja este video, sin buscar
    cover_is_thumb: bool = False  # portada = miniatura 16:9 de video → recortar en cuadrado
    soundcloud_url: str = ""  # link de SoundCloud: se baja este tema, sin buscar

    @property
    def artist(self) -> str:
        return ", ".join(self.artists)

    @property
    def main_artist(self) -> str:
        return self.album_artist or (self.artists[0] if self.artists else "Unknown Artist")

    @property
    def duration_s(self) -> float:
        return self.duration_ms / 1000

    @property
    def spotify_url(self) -> str:
        return f"https://open.spotify.com/track/{self.spotify_id}" if self.spotify_id else ""


@dataclass
class Match:
    """Audio a bajar para un Track: candidato de YouTube Music, el video del link de YouTube
    o el tema del link de SoundCloud (`page_url`)."""

    video_id: str
    title: str
    artists: list[str]
    duration_s: float
    result_type: str  # "song" | "video"
    score: float = 0.0
    album: str = ""
    page_url: str = ""  # URL directa (SoundCloud); si está, gana sobre el video de YouTube

    @property
    def url(self) -> str:
        if self.page_url:
            return self.page_url
        host = "music.youtube.com" if self.result_type == "song" else "www.youtube.com"
        return f"https://{host}/watch?v={self.video_id}"


@dataclass
class SourceAudio:
    path: Path
    codec: str
    bitrate_kbps: float | None
    sample_rate: int | None


@dataclass
class Result:
    track: Track
    match: Match | None = None
    source: SourceAudio | None = None
    output: Path | None = None
    error: str = ""
    skipped: bool = False
    alternatives: list[Match] = field(default_factory=list)  # otros matches por si falla
