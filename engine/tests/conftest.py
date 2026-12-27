import shutil
import struct
import wave
from pathlib import Path

import pytest

from spoti_dl.models import Track

# Bytes con cabecera JPEG para probar portadas sin red (no hace falta que sea una imagen válida).
TINY_JPEG = bytes.fromhex(
    "ffd8ffe000104a46494600010100000100010000ffdb004300080606070605080707070909080a0c140d0c0b0b0c19"
    "12130f141d1a1f1e1d1a1c1c20242e2720222c231c1c2837292c30313434341f27393d38323c2e333432ffc0000b08"
    "0001000101011100ffc4001f0000010501010101010100000000000000000102030405060708090a0bffc400b51000"
    "02010303020403050504040000017d01020300041105122131410613516107227114328191a1082342b1c11552d1f0"
    "2433627282090a161718191a25262728292a3435363738393a434445464748494a535455565758595a636465666768"
    "696a737475767778797a838485868788898a92939495969798999aa2a3a4a5a6a7a8a9aab2b3b4b5b6b7b8b9bac2c3"
    "c4c5c6c7c8c9cad2d3d4d5d6d7d8d9dae1e2e3e4e5e6e7e8e9eaf1f2f3f4f5f6f7f8f9faffda0008010100003f00fb"
    "d3ffd9"
)


@pytest.fixture
def track() -> Track:
    return Track(
        title="Persiana Americana",
        artists=["Soda Stereo"],
        album="Signos",
        album_artist="Soda Stereo",
        duration_ms=287_000,
        track_no=3,
        track_total=8,
        disc_no=1,
        disc_total=1,
        year="1986-11-10",
        isrc="ARF038600003",
        genres=["rock en español"],
        cover_url="",
        spotify_id="0" * 22,
    )


@pytest.fixture
def wav_file(tmp_path: Path) -> Path:
    """WAV de 0,1 s de silencio generado sin ffmpeg."""
    p = tmp_path / "test.wav"
    with wave.open(str(p), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(44100)
        w.writeframes(struct.pack("<hh", 0, 0) * 4410)
    return p


needs_ffmpeg = pytest.mark.skipif(
    not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="ffmpeg no está en el PATH"
)
