from dataclasses import replace
from pathlib import Path

from spoti_dl.naming import plan_paths, safe_name, track_filename, track_path


def test_safe_name_removes_invalid_chars():
    assert safe_name('AC/DC: "Back" <in> Black?*|') == "AC_DC_ _Back_ _in_ Black___"


def test_safe_name_trailing_dots_and_reserved():
    assert safe_name("Hello...  ") == "Hello"
    assert safe_name("CON") == "_CON"
    assert safe_name("   ") == "Unknown"


def test_safe_name_truncates():
    assert len(safe_name("x" * 500)) <= 120


def test_track_path(track):
    p = track_path(Path("out"), track, "wav")
    assert p == Path("out") / "Soda Stereo" / "Signos (1986)" / "03 - Persiana Americana.wav"


def test_track_filename_multi_disc(track):
    track.disc_total, track.disc_no = 2, 2
    assert track_filename(track, ".flac") == "2-03 - Persiana Americana.flac"


def test_track_filename_without_number(track):
    track.track_no = 0
    assert track_filename(track, "wav") == "Persiana Americana.wav"


# ---------------------------------------------------------------- plan_paths

OUT = Path("out")
ALBUM_DIR = OUT / "Soda Stereo" / "Signos (1986)"


def _t(track, title, source, album="Signos", n=0):
    t = replace(track, title=title, source=source, album=album, track_no=n)
    return t


def test_album_link_goes_to_album_folder(track):
    tracks = [_t(track, "Uno", "album", n=1), _t(track, "Dos", "album", n=2)]
    assert plan_paths(OUT, tracks, "wav", lambda p: False) == [
        ALBUM_DIR / "01 - Uno.wav",
        ALBUM_DIR / "02 - Dos.wav",
    ]


def test_single_album_link_track_still_in_folder(track):
    paths = plan_paths(OUT, [_t(track, "Uno", "album", n=1)], "wav", lambda p: False)
    assert paths == [ALBUM_DIR / "01 - Uno.wav"]


def test_playlist_loose_tracks_go_to_root(track):
    tracks = [
        _t(track, "Uno", "playlist", album="Signos"),
        _t(track, "Otro", "playlist", album="Otro Álbum"),
    ]
    assert plan_paths(OUT, tracks, "flac", lambda p: False) == [
        OUT / "Soda Stereo - Uno.flac",
        OUT / "Soda Stereo - Otro.flac",
    ]


def test_playlist_same_album_tracks_grouped(track):
    tracks = [
        _t(track, "Uno", "playlist"),
        _t(track, "Suelto", "playlist", album="Otro"),
        _t(track, "Dos", "playlist"),
    ]
    assert plan_paths(OUT, tracks, "wav", lambda p: False) == [
        ALBUM_DIR / "Uno.wav",
        OUT / "Soda Stereo - Suelto.wav",
        ALBUM_DIR / "Dos.wav",
    ]


def test_playlist_track_matches_existing_album_folder(track):
    exists = {ALBUM_DIR}.__contains__
    tracks = [_t(track, "Uno", "playlist"), _t(track, "Suelto", "track", album="")]
    assert plan_paths(OUT, tracks, "wav", exists) == [
        ALBUM_DIR / "Uno.wav",
        OUT / "Soda Stereo - Suelto.wav",
    ]


def test_loose_track_without_album_never_grouped(track):
    tracks = [_t(track, "A", "playlist", album=""), _t(track, "B", "playlist", album="")]
    assert plan_paths(OUT, tracks, "wav", lambda p: True) == [
        OUT / "Soda Stereo - A.wav",
        OUT / "Soda Stereo - B.wav",
    ]
