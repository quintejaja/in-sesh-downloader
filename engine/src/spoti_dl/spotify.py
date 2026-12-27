"""Metadata desde Spotify. Nunca baja audio (tiene DRM).

Fuente principal: Web API con client credentials (spotipy).
Fallback sin credenciales: la página pública /embed/, que trae JSON en __NEXT_DATA__.
El fallback no siempre trae álbum/ISRC, así que el match puede ser menos preciso.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from typing import Any

import requests

from .config import Config
from .models import LinkKind, SpotifyLink, Track

_URL_RE = re.compile(
    r"(?:https?://)?(?:open|play)\.spotify\.com/(?:intl-[a-z]{2}(?:-[a-z]{2})?/)?"
    r"(?:embed/)?(?P<kind>track|album|playlist)/(?P<id>[A-Za-z0-9]{22})"
)
_URI_RE = re.compile(r"^spotify:(?P<kind>track|album|playlist):(?P<id>[A-Za-z0-9]{22})$")
_UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) spoti-dl"}


class SpotifyError(Exception):
    pass


_ANY_RE = re.compile(
    _URL_RE.pattern + r"|spotify:(?P<kind2>track|album|playlist):(?P<id2>[A-Za-z0-9]{22})"
)


def find_links(text: str) -> list[str]:
    """Todos los links de Spotify dentro de un texto cualquiera (portapapeles, mensajes...).

    Devuelve URLs normalizadas, sin repetir y en orden de aparición.
    """
    found: list[str] = []
    for m in _ANY_RE.finditer(text or ""):
        kind, id_ = (m["kind"], m["id"]) if m["kind"] else (m["kind2"], m["id2"])
        url = SpotifyLink(LinkKind(kind), id_).url
        if url not in found:
            found.append(url)
    return found


def parse_url(text: str) -> SpotifyLink:
    """Acepta https://open.spotify.com/..., /intl-es/..., /embed/... y spotify:track:ID."""
    text = text.strip()
    m = _URI_RE.match(text) or _URL_RE.search(text)
    if not m:
        raise SpotifyError(f"No es un link de Spotify válido (track/album/playlist): {text}")
    return SpotifyLink(LinkKind(m["kind"]), m["id"])


def fetch_tracks(link: SpotifyLink, cfg: Config) -> list[Track]:
    tracks = _ApiClient(cfg).fetch(link) if cfg.has_spotify_api else _fetch_embed(link)
    for t in tracks:
        t.source = str(link.kind)
    return tracks


def enrich_from_embed(track: Track) -> None:
    """Completa portada (640px) y año desde /embed/track/<id>. Best effort: si falla, nada.

    Sin claves, los temas de una playlist no traen portada ni año; esto se llama por tema.
    """
    if not track.spotify_id or (track.cover_url and track.year):
        return
    try:
        entity = _embed_entity(SpotifyLink(LinkKind.TRACK, track.spotify_id))
    except (SpotifyError, requests.RequestException, ValueError):
        return
    track.cover_url = track.cover_url or _embed_cover(entity)
    track.year = track.year or ((entity.get("releaseDate") or {}).get("isoString") or "")[:10]
    if not track.duration_ms:
        track.duration_ms = entity.get("duration", 0)


# ---------------------------------------------------------------- Web API


def _best_image(images: list[dict[str, Any]]) -> str:
    if not images:
        return ""
    return max(images, key=lambda i: i.get("width") or 0)["url"]


class _ApiClient:
    def __init__(self, cfg: Config) -> None:
        import spotipy
        from spotipy.oauth2 import SpotifyClientCredentials

        self.sp = spotipy.Spotify(
            auth_manager=SpotifyClientCredentials(cfg.spotify_client_id, cfg.spotify_client_secret),
            requests_timeout=20,
            retries=3,
        )
        self._album_cache: dict[str, dict[str, Any]] = {}

    def fetch(self, link: SpotifyLink) -> list[Track]:
        from spotipy.exceptions import SpotifyException

        try:
            if link.kind is LinkKind.TRACK:
                return [self._track(self.sp.track(link.id))]
            if link.kind is LinkKind.ALBUM:
                return self._album(link.id)
            return self._playlist(link.id)
        except SpotifyException as e:
            raise SpotifyError(f"Spotify API respondió {e.http_status}: {e.msg}") from e

    def _album_meta(self, album_id: str) -> dict[str, Any]:
        if album_id not in self._album_cache:
            self._album_cache[album_id] = self.sp.album(album_id)
        return self._album_cache[album_id]

    def _track(self, t: dict[str, Any], album: dict[str, Any] | None = None) -> Track:
        album = album or t.get("album") or {}
        full_album = self._album_meta(album["id"]) if album.get("id") else album
        disc_total = max(
            (it.get("disc_number", 1) for it in (full_album.get("tracks") or {}).get("items", [])),
            default=1,
        )
        album_artists = [a["name"] for a in full_album.get("artists", [])]
        return Track(
            title=t["name"],
            artists=[a["name"] for a in t.get("artists", [])],
            album=full_album.get("name", ""),
            album_artist=album_artists[0] if album_artists else "",
            duration_ms=t.get("duration_ms", 0),
            track_no=t.get("track_number", 0),
            track_total=full_album.get("total_tracks", 0),
            disc_no=t.get("disc_number", 1),
            disc_total=disc_total,
            year=full_album.get("release_date", ""),
            isrc=(t.get("external_ids") or {}).get("isrc", ""),
            genres=list(full_album.get("genres") or []),
            cover_url=_best_image(full_album.get("images", [])),
            spotify_id=t.get("id") or "",
        )

    def _album(self, album_id: str) -> list[Track]:
        album = self._album_meta(album_id)
        ids: list[str] = []
        page = album["tracks"]
        while page:
            ids += [it["id"] for it in page["items"] if it.get("id")]
            page = self.sp.next(page) if page.get("next") else None
        tracks: list[Track] = []
        for i in range(0, len(ids), 50):  # /tracks trae ISRC, la lista del álbum no
            tracks += [self._track(t, album) for t in self.sp.tracks(ids[i : i + 50])["tracks"]]
        return tracks

    def _playlist(self, playlist_id: str) -> list[Track]:
        tracks: list[Track] = []
        page = self.sp.playlist_items(playlist_id, additional_types=("track",))
        while page:
            for item in page["items"]:
                t = item.get("track")
                if t and t.get("type") == "track" and t.get("id") and not t.get("is_local"):
                    tracks.append(self._track(t))
            page = self.sp.next(page) if page.get("next") else None
        return tracks


# ---------------------------------------------------------------- Embed (sin credenciales)


def _embed_entity(link: SpotifyLink) -> dict[str, Any]:
    url = f"https://open.spotify.com/embed/{link.kind}/{link.id}"
    r = requests.get(url, headers=_UA, timeout=20)
    if r.status_code != 200:
        raise SpotifyError(f"Spotify embed respondió {r.status_code} para {url}")
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.+?)</script>', r.text, re.S)
    if not m:
        raise SpotifyError(
            "No se encontró metadata en el embed (¿cambió Spotify?). Usá credenciales."
        )
    data = json.loads(m.group(1))
    try:
        return data["props"]["pageProps"]["state"]["data"]["entity"]
    except KeyError as e:
        raise SpotifyError(
            "Formato de embed inesperado. Configurá SPOTIFY_CLIENT_ID/SECRET."
        ) from e


def _embed_cover(entity: dict[str, Any]) -> str:
    images = (entity.get("visualIdentity") or {}).get("image") or entity.get("coverArt", {}).get(
        "sources", []
    )
    if not images:
        return ""
    return max(images, key=lambda i: i.get("maxHeight") or i.get("height") or 0)["url"]


def _fetch_embed(link: SpotifyLink) -> list[Track]:
    entity = _embed_entity(link)
    cover = _embed_cover(entity)
    year = ((entity.get("releaseDate") or {}).get("isoString") or "")[:10]

    if link.kind is LinkKind.TRACK:
        return [
            Track(
                title=entity.get("name") or entity.get("title", ""),
                artists=[a["name"] for a in entity.get("artists", [])]
                or [entity.get("subtitle", "")],
                album="",
                duration_ms=entity.get("duration", 0),
                year=year,
                cover_url=cover,
                spotify_id=link.id,
            )
        ]

    items = list(_iter_embed_tracklist(entity))
    is_album = link.kind is LinkKind.ALBUM
    return [
        Track(
            title=it.get("title", ""),
            artists=[s.strip() for s in it.get("subtitle", "").split(",") if s.strip()],
            album=entity.get("name", "") if is_album else "",
            album_artist=entity.get("subtitle", "") if is_album else "",
            duration_ms=it.get("duration", 0),
            track_no=n if is_album else 0,
            track_total=len(items) if is_album else 0,
            year=year if is_album else "",
            cover_url=cover if is_album else "",
            spotify_id=it.get("uri", "").rsplit(":", 1)[-1],
        )
        for n, it in enumerate(items, start=1)
    ]


def _iter_embed_tracklist(entity: dict[str, Any]) -> Iterator[dict[str, Any]]:
    yield from (
        t for t in entity.get("trackList", []) if t.get("uri", "").startswith("spotify:track")
    )
