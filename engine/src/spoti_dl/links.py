"""Reconoce de qué servicio es cada link. Sin I/O.

El modo elegido en el menú (Spotify / YouTube / SoundCloud) es solo de presentación: un link de
cualquiera de los servicios se baja igual, con su propia lógica.
"""

from __future__ import annotations

from typing import Literal

from . import soundcloud, spotify, youtube

Service = Literal["spotify", "youtube", "soundcloud"]


def detect(text: str) -> Service | None:
    if spotify._ANY_RE.search(text or ""):
        return "spotify"
    if youtube.is_youtube(text):
        return "youtube"
    if soundcloud.is_soundcloud(text):
        return "soundcloud"
    return None


def find_all(text: str) -> list[str]:
    """Links de Spotify, YouTube y SoundCloud de un texto: normalizados, sin repetir, en orden."""
    hits = [(m.start(), url) for m in spotify._ANY_RE.finditer(text or "")
            for url in spotify.find_links(m.group(0))]  # fmt: skip
    hits += list(youtube.iter_links(text))
    hits += list(soundcloud.iter_links(text))
    found: list[str] = []
    for _, url in sorted(hits):
        if url not in found:
            found.append(url)
    return found
