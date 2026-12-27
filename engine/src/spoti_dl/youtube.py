"""Links de YouTube / YouTube Music → Tracks. El audio se baja de ese mismo video (sin búsqueda).

Tipos de link:
- video:    youtube.com/watch?v=, youtu.be/, /shorts/, /live/, music.youtube.com/watch?v=
- playlist: youtube.com/playlist?list=PL… (o music.youtube.com/playlist?list=…)
- album:    music.youtube.com/playlist?list=OLAK5uy_… o music.youtube.com/browse/MPREb_…

Un `watch?v=X&list=…` se toma como el video X (es lo que se está viendo; los mixes "RD…"
no tienen fin).

Datos:
- Álbum YTM: `get_album` (número de tema, año, portada cuadrada) + la lista de audio del álbum
  vía yt-dlp, que trae los IDs de audio puro (el álbum de ytmusicapi a veces trae el videoclip).
- Videos y playlists: datos básicos al leer el link; `enrich()` (lo llama el pipeline, por tema)
  completa título/artistas limpios, álbum, año y portada desde YouTube Music.
Las funciones que convierten respuestas en Tracks son puras y se testean con fixtures.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from .matcher import BAD_WORDS, DURATION_TOLERANCE_S, normalize, score_candidate
from .models import Match, Track


class YouTubeError(Exception):
    pass


class YTKind(StrEnum):
    VIDEO = "video"
    PLAYLIST = "playlist"
    ALBUM = "album"


@dataclass(frozen=True)
class YouTubeLink:
    kind: YTKind
    id: str

    @property
    def url(self) -> str:
        if self.kind == YTKind.VIDEO:
            return f"https://www.youtube.com/watch?v={self.id}"
        if self.id.startswith("MPREb_"):
            return f"https://music.youtube.com/browse/{self.id}"
        host = "music.youtube.com" if self.kind == YTKind.ALBUM else "www.youtube.com"
        return f"https://{host}/playlist?list={self.id}"


_VID = r"[A-Za-z0-9_-]{11}"
_HOST = r"(?:https?://)?(?:(?:www|m|music)\.)?"
_ANY_RE = re.compile(
    rf"{_HOST}youtube\.com/watch\?(?:[^\s#]*?&)?v=(?P<v1>{_VID})"
    rf"|(?:https?://)?youtu\.be/(?P<v2>{_VID})"
    rf"|{_HOST}youtube\.com/(?:shorts|live|embed)/(?P<v3>{_VID})"
    rf"|{_HOST}youtube\.com/playlist\?(?:[^\s#]*?&)?list=(?P<list>[A-Za-z0-9_-]+)"
    rf"|{_HOST}youtube\.com/browse/(?P<browse>MPREb_[A-Za-z0-9_-]+)"
)


def _to_link(m: re.Match[str]) -> YouTubeLink:
    vid = m["v1"] or m["v2"] or m["v3"]
    if vid:
        return YouTubeLink(YTKind.VIDEO, vid)
    if m["browse"]:
        return YouTubeLink(YTKind.ALBUM, m["browse"])
    lst = m["list"]
    if lst.startswith("RD"):
        raise YouTubeError(
            "Ese link es un mix de YouTube (no tiene fin). Pegá el link de un video o de una "
            "playlist común."
        )
    kind = YTKind.ALBUM if lst.startswith("OLAK5uy_") else YTKind.PLAYLIST
    return YouTubeLink(kind, lst)


def iter_links(text: str):
    """(posición, URL normalizada) de cada link de YouTube en el texto. Saltea los mixes."""
    for m in _ANY_RE.finditer(text or ""):
        try:
            yield m.start(), _to_link(m).url
        except YouTubeError:
            continue


def find_links(text: str) -> list[str]:
    """Todos los links de YouTube de un texto: normalizados, sin repetir, en orden."""
    found: list[str] = []
    for _, url in iter_links(text):
        if url not in found:
            found.append(url)
    return found


def is_youtube(text: str) -> bool:
    return bool(_ANY_RE.search(text or ""))


def parse_url(text: str) -> YouTubeLink:
    m = _ANY_RE.search(text.strip())
    if not m:
        raise YouTubeError(f"No es un link de YouTube válido (video/playlist/álbum): {text}")
    return _to_link(m)


# ------------------------------------------------------------------ títulos

_TITLE_NOISE = re.compile(
    r"\s*[\(\[][^\)\]]*\b(?:official|oficial|video|videoclip|clip|audio|lyrics?|letra|"
    r"visuali[sz]er|hd|hq|4k|mv)\b[^\)\]]*[\)\]]",
    re.I,
)
_TRAILING = re.compile(r"\s*(?:\||//)\s*.*$")  # "Tema | Official Video", "Tema // Sello"
_DASH = re.compile(r"\s+[-–—]\s+")
_PARENS = re.compile(r"\s*[\(\[][^\)\]]*[\)\]]")
_CHANNEL_NOISE = re.compile(r"\s*-\s*Topic$|VEVO$|\s+Official$", re.I)


def clean_channel(name: str) -> str:
    return _CHANNEL_NOISE.sub("", name or "").strip()


def split_artists(text: str) -> list[str]:
    parts = re.split(r"\s*(?:,|&|\bx\b)\s*", text)
    return [p.strip() for p in parts if p.strip()]


def split_title(title: str, channel: str = "") -> tuple[list[str], str]:
    """'Artista - Tema (Official Video)' → (['Artista'], 'Tema'). Sin guion: artista = canal."""
    clean = _TRAILING.sub("", _TITLE_NOISE.sub("", title or "")).strip()
    parts = _DASH.split(clean, maxsplit=1)
    if len(parts) == 2 and parts[0] and parts[1]:
        return split_artists(parts[0]), parts[1].strip()
    artist = clean_channel(channel)
    return ([artist] if artist else []), clean or title


# ------------------------------------------------------------------ portadas


def big_cover(url: str) -> str:
    """Las portadas de YT Music aceptan el tamaño en la URL: pedimos 1200 px."""
    if "googleusercontent.com" in url:
        return re.sub(r"=w\d+-h\d+.*$", "=w1200-h1200-l90-rj", url)
    return url


def video_thumb(video_id: str) -> str:
    """Miniatura 16:9 del video; artwork la recorta en cuadrado (cover_is_thumb)."""
    return f"https://i.ytimg.com/vi/{video_id}/maxresdefault.jpg"


def _best_thumb(thumbs: list[dict[str, Any]] | None) -> str:
    if not thumbs:
        return ""
    return big_cover(max(thumbs, key=lambda t: t.get("width") or 0).get("url", ""))


def _secs(length: str | None) -> int:
    """'3:33' / '1:02:03' → segundos."""
    total = 0
    for part in (length or "").split(":"):
        if not part.isdigit():
            return 0
        total = total * 60 + int(part)
    return total


# ------------------------------------------------------------------ respuestas → Track


def track_from_entry(entry: dict[str, Any], source: str = "playlist") -> Track:
    """Una entrada de playlist de yt-dlp (extract_flat) → Track con datos básicos."""
    vid = entry.get("id") or ""
    artists, title = split_title(entry.get("title") or "", entry.get("channel") or
                                 entry.get("uploader") or "")  # fmt: skip
    return Track(
        title=title,
        artists=artists or ["Unknown Artist"],
        album="",
        duration_ms=int((entry.get("duration") or 0) * 1000),
        cover_url=video_thumb(vid),
        cover_is_thumb=True,
        youtube_id=vid,
        source=source,
    )


def tracks_from_album(album: dict[str, Any], audio_ids: list[str] | None = None) -> list[Track]:
    """`get_album` → Tracks numerados. `audio_ids` (lista de audio del álbum, mismo orden)
    reemplaza los IDs de videoclip que a veces trae el álbum."""
    rows = [t for t in album.get("tracks") or [] if t.get("videoId")]
    use_audio = audio_ids is not None and len(audio_ids) == len(rows)
    album_artists = [a["name"] for a in album.get("artists") or [] if a.get("name")]
    cover = _best_thumb(album.get("thumbnails"))
    tracks: list[Track] = []
    for i, t in enumerate(rows):
        artists = [a["name"] for a in t.get("artists") or [] if a.get("name")] or album_artists
        tracks.append(
            Track(
                title=t.get("title") or "",
                artists=artists or ["Unknown Artist"],
                album=album.get("title") or "",
                duration_ms=int((t.get("duration_seconds") or _secs(t.get("duration"))) * 1000),
                album_artist=album_artists[0] if album_artists else "",
                track_no=t.get("trackNumber") or i + 1,
                track_total=album.get("trackCount") or len(rows),
                year=str(album.get("year") or ""),
                cover_url=cover,
                youtube_id=audio_ids[i] if use_audio else t["videoId"],  # type: ignore[index]
                source="album",
            )
        )
    return tracks


def apply_album(track: Track, album: dict[str, Any]) -> None:
    """Completa álbum, año, nº de tema y portada cuadrada de un tema suelto."""
    track.album = album.get("title") or track.album
    track.year = str(album.get("year") or track.year)
    names = [a["name"] for a in album.get("artists") or [] if a.get("name")]
    track.album_artist = names[0] if names else track.album_artist
    rows = album.get("tracks") or []
    track.track_total = album.get("trackCount") or len(rows)
    want = normalize(_PARENS.sub("", track.title))
    for i, row in enumerate(rows):
        if normalize(_PARENS.sub("", row.get("title") or "")) == want:
            track.track_no = row.get("trackNumber") or i + 1
            break
    if cover := _best_thumb(album.get("thumbnails")):
        track.cover_url, track.cover_is_thumb = cover, False


# ------------------------------------------------------------------ red


def _flat_playlist(list_id: str) -> tuple[str, list[dict[str, Any]]]:
    from yt_dlp import YoutubeDL
    from yt_dlp.utils import DownloadError as YtDlpError

    from .downloader import QuietLogger, friendly_error

    opts = {"quiet": True, "no_warnings": True, "extract_flat": "in_playlist",
            "logger": QuietLogger()}  # fmt: skip
    try:
        with YoutubeDL(opts) as ydl:
            info = ydl.extract_info(f"https://www.youtube.com/playlist?list={list_id}",
                                    download=False)  # fmt: skip
    except YtDlpError as e:
        raise YouTubeError(friendly_error(str(e))) from e
    entries = [e for e in info.get("entries") or [] if e and e.get("id")]
    return info.get("title") or "", entries


def _video_track(yt, video_id: str) -> Track:
    try:
        details = yt.get_song(video_id).get("videoDetails") or {}
    except Exception as e:  # ytmusicapi tira excepciones genéricas
        raise YouTubeError(f"No pude leer el video {video_id}: {e}") from e
    if not details:
        raise YouTubeError(f"El video {video_id} no existe o es privado.")
    artists, title = split_title(details.get("title") or "", details.get("author") or "")
    return Track(
        title=title,
        artists=artists or ["Unknown Artist"],
        album="",
        duration_ms=int(details.get("lengthSeconds") or 0) * 1000,
        cover_url=video_thumb(video_id),
        cover_is_thumb=True,
        youtube_id=video_id,
        source="track",
    )


def fetch_tracks(link: YouTubeLink) -> list[Track]:
    from ytmusicapi import YTMusic

    yt = YTMusic()
    if link.kind == YTKind.VIDEO:
        return [_video_track(yt, link.id)]
    if link.kind == YTKind.ALBUM:
        try:
            browse = link.id if link.id.startswith("MPREb_") else yt.get_album_browse_id(link.id)
            album = yt.get_album(browse)
        except Exception as e:
            raise YouTubeError(f"No pude leer el álbum de YouTube Music: {e}") from e
        audio_ids = None
        if pid := album.get("audioPlaylistId"):
            try:
                audio_ids = [e["id"] for e in _flat_playlist(pid)[1]]
            except YouTubeError:
                audio_ids = None  # quedan los IDs del álbum
        return tracks_from_album(album, audio_ids)
    _, entries = _flat_playlist(link.id)
    if not entries:
        raise YouTubeError("La playlist está vacía o es privada.")
    return [track_from_entry(e) for e in entries]


def enrich(track: Track, yt) -> None:
    """Best effort, por tema: con YouTube Music completa título/artistas limpios, álbum, año,
    nº de tema y portada cuadrada. Si el video es un videoclip y existe la versión de audio con
    la misma duración, baja esa (sin intros ni efectos del clip). Si algo falla, no hace nada."""
    if track.source == "album":
        return
    try:
        row = yt.get_watch_playlist(videoId=track.youtube_id, limit=1)["tracks"][0]
    except Exception:
        return
    kind = row.get("videoType") or ""
    if kind not in ("MUSIC_VIDEO_TYPE_ATV", "MUSIC_VIDEO_TYPE_OMV"):
        return  # video común: quedan los datos sacados del título
    track.title = row.get("title") or track.title
    track.artists = [a["name"] for a in row.get("artists") or [] if a.get("name")] or track.artists
    track.year = str(row.get("year") or track.year)
    album_id = (row.get("album") or {}).get("id")
    if not album_id:
        album_id = _audio_version(track, yt)
    if not album_id:
        return
    try:
        apply_album(track, yt.get_album(album_id))
    except Exception:
        return


def _audio_version(track: Track, yt) -> str:
    """Para videoclips: busca el mismo tema como "song". Devuelve el id del álbum, y si dura
    lo mismo cambia `youtube_id` por el de audio."""
    try:
        results = yt.search(f"{track.artists[0]} {track.title}", filter="songs", limit=5)
    except Exception:
        return ""
    best: tuple[float, dict[str, Any]] | None = None
    for r in results:
        if not r.get("videoId") or not same_song(track, r):
            continue
        cand = Match(
            video_id=r["videoId"],
            title=r.get("title") or "",
            artists=[a["name"] for a in r.get("artists") or [] if a.get("name")],
            duration_s=float(r.get("duration_seconds") or 0),
            result_type="song",
        )
        score = score_candidate(track, cand)  # desempata por duración
        if best is None or score > best[0]:
            best = (score, r)
    if best is None:
        return ""
    r = best[1]
    if abs(float(r.get("duration_seconds") or 0) - track.duration_s) <= DURATION_TOLERANCE_S:
        track.youtube_id = r["videoId"]
    return (r.get("album") or {}).get("id") or ""


def same_song(track: Track, result: dict[str, Any]) -> bool:
    """¿Es el mismo tema (título y artista), sin importar la duración? Un videoclip suele
    durar más que la canción por intros; para tomar los datos del álbum alcanza con esto."""
    title = result.get("title") or ""
    if normalize(_PARENS.sub("", title)) != normalize(_PARENS.sub("", track.title)):
        return False  # "(Radio Edit)", "(Remastered)"... no cambian el tema
    low = title.lower()
    if any(w in low and w not in track.title.lower() for w in BAD_WORDS):
        return False
    names = {normalize(a.get("name") or "") for a in result.get("artists") or []}
    return bool(track.artists) and normalize(track.artists[0]) in names
