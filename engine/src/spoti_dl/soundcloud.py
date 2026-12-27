"""Links de SoundCloud: temas y sets (álbumes, EPs y playlists).

El link ya dice qué audio bajar (`Track.soundcloud_url`, sin búsqueda). Los datos salen de la
API pública de SoundCloud vía yt-dlp. `parse_url`, `find_links` y `track_from_info` son puros;
la red está solo en `resolve_short` y `fetch_tracks`.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from .models import Track
from .youtube import split_artists, split_title


class SoundCloudError(Exception):
    pass


class SCKind(StrEnum):
    TRACK = "track"
    SET = "set"
    SHORT = "short"  # on.soundcloud.com/xxxx: hay que seguir la redirección para saber qué es


@dataclass(frozen=True)
class SoundCloudLink:
    kind: SCKind
    id: str  # "usuario/tema", "usuario/sets/nombre" (+ "/s-token" si es privado) o el código corto

    @property
    def url(self) -> str:
        host = "on.soundcloud.com" if self.kind == SCKind.SHORT else "soundcloud.com"
        return f"https://{host}/{self.id}"


_ANY_RE = re.compile(r"(?:https?://)?(?:(?:www|m|on)\.)?soundcloud\.com/[^\s<>\"'()\[\]]+", re.I)
_HOST_RE = re.compile(r"^(?:https?://)?(?:(?:www|m|on)\.)?soundcloud\.com/", re.I)
_SEGMENT = re.compile(r"^[\w:-]+$")
# Páginas de SoundCloud que no son de un usuario.
_RESERVED = {"you", "stations", "search", "charts", "upload", "settings", "messages", "feed",
             "notifications", "pages", "terms-of-use", "mobile", "jobs", "imprint", "people",
             "tags", "signin", "login", "logout", "popular", "pro", "artists"}  # fmt: skip
# Pestañas de un perfil ("soundcloud.com/artista/likes"): no son un tema.
_PROFILE_TABS = {"tracks", "albums", "sets", "reposts", "likes", "spotlight", "comments",
                 "followers", "following", "popular-tracks", "recommended"}  # fmt: skip

_PROFILE_MSG = (
    "Ese link es un perfil de SoundCloud. Pegá el link de un tema o de un set (álbum/playlist)."
)


def parse_url(url: str) -> SoundCloudLink:
    raw = (url or "").strip()
    if not _HOST_RE.match(raw):
        raise SoundCloudError(f"No es un link de SoundCloud: {url}")
    short = raw.lower().split("//")[-1].startswith("on.")
    path = _HOST_RE.sub("", raw).split("?", 1)[0].split("#", 1)[0]
    parts = [p for p in path.split("/") if p]
    if not parts or not all(_SEGMENT.match(p) for p in parts):
        raise SoundCloudError(f"No entiendo ese link de SoundCloud: {url}")
    if short:
        return SoundCloudLink(SCKind.SHORT, parts[0])
    if parts[0].lower() in _RESERVED:
        raise SoundCloudError(f"Ese link de SoundCloud no es un tema ni un set: {url}")
    if len(parts) == 1:
        raise SoundCloudError(_PROFILE_MSG)
    if parts[1] == "sets":
        if len(parts) < 3:
            raise SoundCloudError(_PROFILE_MSG)
        keep = parts[:3] + [p for p in parts[3:4] if p.startswith("s-")]
        return SoundCloudLink(SCKind.SET, "/".join(keep))
    if parts[1] in _PROFILE_TABS and len(parts) == 2:
        raise SoundCloudError(_PROFILE_MSG)
    if len(parts) > 2 and not parts[2].startswith("s-"):
        # "artista/tema/recommended", "artista/tema/sets": páginas alrededor del tema.
        raise SoundCloudError(f"Ese link de SoundCloud no es un tema ni un set: {url}")
    return SoundCloudLink(SCKind.TRACK, "/".join(parts[:3]))


def iter_links(text: str) -> Iterator[tuple[int, str]]:
    """(posición, url normalizada) de cada link válido; saltea perfiles y páginas sueltas."""
    for m in _ANY_RE.finditer(text or ""):
        try:
            yield m.start(), parse_url(m.group(0).rstrip(".,;")).url
        except SoundCloudError:
            continue


def find_links(text: str) -> list[str]:
    found: list[str] = []
    for _, url in iter_links(text):
        if url not in found:
            found.append(url)
    return found


def is_soundcloud(text: str) -> bool:
    return bool(_ANY_RE.search(text or ""))


# ------------------------------------------------------------------ datos → Track

ALBUM_TYPES = {"album", "ep", "single", "compilation"}  # set_type de SoundCloud
# "[FREE DOWNLOAD]", "(Out Now)", "PREMIERE: ..." y similares que los sellos ponen en el título.
_PROMO = re.compile(
    r"\s*[\(\[\*]\s*(?:free\s*(?:download|dl)|out\s*now|premiere|exclusive)[^\)\]\*]*[\)\]\*]"
    r"|^\s*(?:premiere|exclusive)\s*[:|-]\s*",
    re.I,
)
_ART_SIZE = re.compile(r"-(?:[0-9a-z]+)\.(?:jpg|png)$")


def clean_title(title: str) -> str:
    return re.sub(r"\s{2,}", " ", _PROMO.sub("", title or "")).strip() or (title or "")


def big_cover(url: str) -> str:
    """Las portadas de SoundCloud aceptan el tamaño en la URL: 1080x1080, cuadrada, en JPEG."""
    if "sndcdn.com" in url:
        return _ART_SIZE.sub("-t1080x1080.jpg", url)
    return url


def cover_of(info: dict[str, Any]) -> str:
    thumbs = info.get("thumbnails") or []
    url = next((t.get("url") for t in thumbs if t.get("id") == "original"), "")
    return big_cover(url or info.get("thumbnail") or (thumbs[-1].get("url") if thumbs else ""))


def _year(info: dict[str, Any]) -> str:
    """Año de lanzamiento (o de subida). Sin procesar, yt-dlp solo trae timestamps."""
    if date := info.get("release_date") or info.get("upload_date"):
        return str(date)[:4]
    ts = info.get("release_timestamp") or info.get("timestamp")
    return str(datetime.fromtimestamp(ts, UTC).year) if ts else ""


def track_from_info(
    info: dict[str, Any],
    set_info: dict[str, Any] | None = None,
    index: int = 0,
    total: int = 0,
) -> Track:
    """Info de yt-dlp de un tema (y del set del que vino) → Track."""
    uploader = info.get("uploader") or (set_info or {}).get("uploader") or ""
    publisher = (info.get("artists") or [""])[0]  # artista que cargó el sello, si lo hay
    artists, title = split_title(clean_title(info.get("title") or ""), publisher or uploader)
    if publisher:
        artists = split_artists(publisher)
    track = Track(
        title=title or info.get("title") or "",
        artists=artists or ([uploader] if uploader else []),
        album="",
        duration_ms=round((info.get("duration") or 0) * 1000),
        year=_year(info),
        genres=list(info.get("genres") or []),
        cover_url=cover_of(info),
        soundcloud_url=info.get("webpage_url") or "",
        source="track",
    )
    if set_info is not None:
        track.source = "playlist"
        if (set_info.get("album_type") or "") in ALBUM_TYPES:
            track.source = "album"
            track.album = set_info.get("album") or set_info.get("title") or ""
            track.album_artist = set_info.get("album_artist") or set_info.get("uploader") or ""
            track.track_no, track.track_total = index, total
            track.year = _year(set_info) or track.year
            track.cover_url = cover_of(set_info) or track.cover_url  # misma tapa en todo el álbum
    return track


def track_from_slug(url: str, set_info: dict[str, Any], index: int, total: int) -> Track:
    """Tema de un set que no se pudo leer (bloqueado, borrado): queda con el nombre del link
    para que el resumen muestre el error en vez de desaparecer."""
    slug = url.rstrip("/").split("/")[-1]
    info = {"title": slug.replace("-", " "), "webpage_url": url,
            "uploader": set_info.get("uploader") or ""}  # fmt: skip
    return track_from_info(info, set_info, index, total)


# ------------------------------------------------------------------ red


def _extract(url: str) -> dict[str, Any]:
    from yt_dlp import YoutubeDL
    from yt_dlp.utils import DownloadError as YtDlpError

    from .downloader import QuietLogger, friendly_error

    opts = {"quiet": True, "no_warnings": True, "logger": QuietLogger(),
            "extract_flat": "in_playlist"}  # fmt: skip
    try:
        with YoutubeDL(opts) as ydl:
            return ydl.extract_info(url, download=False, process=False) or {}
    except YtDlpError as e:
        raise SoundCloudError(friendly_error(str(e))) from e


def resolve_short(link: SoundCloudLink) -> SoundCloudLink:
    """on.soundcloud.com/xxxx → el link real (sigue la redirección)."""
    import requests

    try:
        r = requests.get(link.url, allow_redirects=True, timeout=15)
    except requests.RequestException as e:
        raise SoundCloudError(f"No pude abrir el link corto de SoundCloud: {e}") from e
    final = parse_url(r.url)
    if final.kind == SCKind.SHORT:
        raise SoundCloudError(f"No pude abrir el link corto de SoundCloud: {link.url}")
    return final


def fetch_tracks(link: SoundCloudLink, jobs: int = 4) -> list[Track]:
    if link.kind == SCKind.SHORT:
        link = resolve_short(link)
    info = _extract(link.url)
    if link.kind == SCKind.TRACK:
        return [track_from_info(info)]

    entries = [e for e in (info.get("entries") or []) if e and e.get("url")]
    if not entries:
        raise SoundCloudError("Ese set de SoundCloud está vacío o es privado.")
    total = len(entries)

    def one(item: tuple[int, dict[str, Any]]) -> Track:
        i, entry = item
        try:
            return track_from_info(_extract(entry["url"]), info, i, total)
        except SoundCloudError:
            return track_from_slug(entry["url"], info, i, total)

    with ThreadPoolExecutor(max_workers=max(1, jobs)) as pool:
        return list(pool.map(one, enumerate(entries, 1)))
