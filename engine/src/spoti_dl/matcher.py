"""Busca en YouTube Music la versión que coincide con un Track de Spotify.

Estrategia: 1) buscar por ISRC (suele dar el audio oficial exacto),
2) buscar "artista - título" en songs, 3) en videos como último recurso.
Cada candidato se puntúa por duración, título y artistas. `score_candidate` es puro y testeable.
"""

from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher
from typing import Any

from .models import Match, Track

MIN_SCORE = 0.55
DURATION_TOLERANCE_S = 3.0
_NOISE = re.compile(
    r"\((?:official|lyric|audio|video|visualizer|hd|hq)[^)]*\)|\[(?:official|lyric|audio|video)[^\]]*\]"
    r"|\b(?:official (?:music )?video|lyrics?|audio)\b",
    re.I,
)
BAD_WORDS = (
    "live",
    "en vivo",
    "cover",
    "karaoke",
    "instrumental",
    "remix",
    "sped up",
    "slowed",
    "8d",
)


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = _NOISE.sub(" ", text.lower())
    text = re.sub(r"\b(feat|ft)\.?\b.*", " ", text)
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return " ".join(text.split())


def _sim(a: str, b: str) -> float:
    a, b = normalize(a), normalize(b)
    if not a or not b:
        return 0.0
    if a == b or a in b or b in a:
        return 1.0
    return SequenceMatcher(None, a, b).ratio()


def score_candidate(track: Track, cand: Match) -> float:
    """0..1. Duración pesa 45 %, título 35 %, artista 20 %; penaliza versiones distintas."""
    diff = abs(track.duration_s - cand.duration_s) if cand.duration_s else 30.0
    if diff <= DURATION_TOLERANCE_S:
        dur = 1.0
    else:
        dur = max(0.0, 1.0 - (diff - DURATION_TOLERANCE_S) / 20.0)

    title = _sim(track.title, cand.title)
    cand_artists = " ".join(cand.artists)
    artist = max((_sim(a, cand_artists) for a in track.artists), default=0.0)
    if artist < 0.5:  # a veces el artista viene en el título del video
        artist = max(artist, max((_sim(a, cand.title) for a in track.artists), default=0.0) * 0.8)

    score = 0.45 * dur + 0.35 * title + 0.20 * artist
    src, dst = track.title.lower(), cand.title.lower()
    if any(w in dst and w not in src for w in BAD_WORDS):
        score -= 0.25
    if cand.result_type == "video":
        score -= 0.05
    return round(max(0.0, min(1.0, score)), 3)


def _to_match(r: dict[str, Any]) -> Match | None:
    vid = r.get("videoId")
    if not vid:
        return None
    return Match(
        video_id=vid,
        title=r.get("title", ""),
        artists=[a["name"] for a in r.get("artists") or [] if a.get("name")],
        duration_s=float(r.get("duration_seconds") or 0),
        result_type=r.get("resultType", "song"),
        album=(r.get("album") or {}).get("name") or "",
    )


class Matcher:
    def __init__(self) -> None:
        from ytmusicapi import YTMusic

        self.yt = YTMusic()

    def _search(self, query: str, filter_: str | None, limit: int = 10) -> list[Match]:
        try:
            results = self.yt.search(query, filter=filter_, limit=limit)
        except Exception:  # ytmusicapi tira excepciones genéricas ante cambios de la API
            return []
        return [m for r in results if (m := _to_match(r))]

    def candidates(self, track: Track) -> list[Match]:
        query = f"{track.artists[0] if track.artists else ''} {track.title}".strip()
        seen: dict[str, Match] = {}
        if track.isrc:
            for m in self._search(track.isrc, "songs", 5):
                seen.setdefault(m.video_id, m)
        for m in self._search(query, "songs"):
            seen.setdefault(m.video_id, m)
        if not any(score_candidate(track, m) >= MIN_SCORE for m in seen.values()):
            for m in self._search(query, "videos"):
                m.result_type = "video"
                seen.setdefault(m.video_id, m)
        for m in seen.values():
            m.score = score_candidate(track, m)
        return sorted(seen.values(), key=lambda m: m.score, reverse=True)

    def good(self, track: Track, limit: int = 3) -> list[Match]:
        """Los mejores candidatos que superan el umbral (el 1º es el elegido, el resto backup)."""
        return [m for m in self.candidates(track) if m.score >= MIN_SCORE][:limit]

    def best(self, track: Track) -> Match | None:
        good = self.good(track, 1)
        return good[0] if good else None
