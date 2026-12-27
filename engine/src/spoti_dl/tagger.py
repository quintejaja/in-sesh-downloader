"""Tags y portada embebida.

WAV:  chunk ID3v2.3 (lo leen Winamp, foobar, Mp3tag, Serato, Rekordbox) + RIFF INFO
      (este último lo escribe ffmpeg en convert.py; ver `riff_info`).
FLAC: Vorbis comments + bloque PICTURE (soporte universal).
"""

from __future__ import annotations

from pathlib import Path

from .artwork import mime_of
from .models import Track

COMMENT = "spoti-dl"


def riff_info(track: Track) -> dict[str, str]:
    """Claves que el muxer WAV de ffmpeg mapea a RIFF INFO (INAM, IART, IPRD, ICRD, IPRT, IGNR)."""
    return {
        "title": track.title,
        "artist": track.artist,
        "album": track.album,
        "date": track.year[:4],
        "track": str(track.track_no) if track.track_no else "",
        "genre": track.genres[0] if track.genres else "",
        "comment": COMMENT,
    }


def _num(n: int, total: int) -> str:
    return f"{n}/{total}" if n and total else (str(n) if n else "")


def tag_wav(path: Path, track: Track, cover: bytes | None) -> None:
    from mutagen.id3 import APIC, COMM, TALB, TCON, TDRC, TIT2, TPE1, TPE2, TPOS, TRCK, TSRC, TXXX
    from mutagen.wave import WAVE

    audio = WAVE(path)
    if audio.tags is None:
        audio.add_tags()
    tags = audio.tags
    tags.delall("APIC")
    frames = [
        TIT2(encoding=3, text=track.title),
        TPE1(encoding=3, text=track.artists or [""]),
        TPE2(encoding=3, text=track.main_artist),
        TALB(encoding=3, text=track.album),
        TRCK(encoding=3, text=_num(track.track_no, track.track_total)),
        TPOS(encoding=3, text=_num(track.disc_no, track.disc_total)),
        TDRC(encoding=3, text=track.year),
        TSRC(encoding=3, text=track.isrc),
        TCON(encoding=3, text=track.genres),
        COMM(encoding=3, lang="eng", desc="", text=COMMENT),
        TXXX(encoding=3, desc="SPOTIFY_URL", text=track.spotify_url),
    ]
    for frame in frames:
        if any(str(t) for t in frame.text):
            tags.delall(frame.HashKey)
            tags.add(frame)
    if cover:
        tags.add(APIC(encoding=3, mime=mime_of(cover), type=3, desc="Cover", data=cover))
    audio.save(v2_version=3)


def tag_flac(path: Path, track: Track, cover: bytes | None) -> None:
    from mutagen.flac import FLAC, Picture

    audio = FLAC(path)
    audio.clear_pictures()
    values = {
        "TITLE": track.title,
        "ARTIST": track.artists,
        "ALBUMARTIST": track.main_artist,
        "ALBUM": track.album,
        "TRACKNUMBER": str(track.track_no) if track.track_no else "",
        "TRACKTOTAL": str(track.track_total) if track.track_total else "",
        "DISCNUMBER": str(track.disc_no) if track.disc_no else "",
        "DISCTOTAL": str(track.disc_total) if track.disc_total else "",
        "DATE": track.year,
        "ISRC": track.isrc,
        "GENRE": track.genres,
        "COMMENT": COMMENT,
        "SPOTIFY_URL": track.spotify_url,
    }
    for key, value in values.items():
        if value:
            audio[key] = value
    if cover:
        pic = Picture()
        pic.type = 3
        pic.mime = mime_of(cover)
        pic.desc = "Cover"
        pic.data = cover
        audio.add_picture(pic)
    audio.save()


def tag_file(path: Path, track: Track, cover: bytes | None) -> None:
    suffix = path.suffix.lower()
    if suffix == ".wav":
        tag_wav(path, track, cover)
    elif suffix == ".flac":
        tag_flac(path, track, cover)
    else:
        raise ValueError(f"No sé taggear {suffix}")
