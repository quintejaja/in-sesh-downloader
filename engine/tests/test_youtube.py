"""Modo YouTube: links, títulos, respuestas de YT Music → Track, pipeline sin búsqueda."""

import json
from pathlib import Path

import pytest

from spoti_dl import artwork, links, youtube
from spoti_dl.models import Track
from spoti_dl.naming import plan_paths
from spoti_dl.youtube import YouTubeError, YTKind

FIXTURES = Path(__file__).parent / "fixtures"
VID = "FGBhQbmPwH8"


@pytest.mark.parametrize(
    ("url", "kind", "id_"),
    [
        (f"https://www.youtube.com/watch?v={VID}", YTKind.VIDEO, VID),
        (f"https://youtube.com/watch?feature=share&v={VID}&t=30", YTKind.VIDEO, VID),
        (f"https://youtu.be/{VID}?si=abc", YTKind.VIDEO, VID),
        (f"https://www.youtube.com/shorts/{VID}", YTKind.VIDEO, VID),
        (f"https://m.youtube.com/watch?v={VID}", YTKind.VIDEO, VID),
        (f"https://music.youtube.com/watch?v={VID}&list=RDAMVM{VID}", YTKind.VIDEO, VID),
        (
            "https://www.youtube.com/playlist?list=PLMC9KNkIncKtPz",
            YTKind.PLAYLIST,
            "PLMC9KNkIncKtPz",
        ),
        ("https://music.youtube.com/playlist?list=OLAK5uy_abc-1", YTKind.ALBUM, "OLAK5uy_abc-1"),
        ("https://music.youtube.com/browse/MPREb_7ltM34kr0mH", YTKind.ALBUM, "MPREb_7ltM34kr0mH"),
    ],
)
def test_parse_url(url, kind, id_):
    link = youtube.parse_url(url)
    assert (link.kind, link.id) == (kind, id_)


def test_parse_url_rejects_mix_playlist_and_garbage():
    with pytest.raises(YouTubeError, match="mix"):
        youtube.parse_url("https://www.youtube.com/playlist?list=RDCLAK5uy_x")
    with pytest.raises(YouTubeError):
        youtube.parse_url("https://vimeo.com/123")


def test_find_links_normalizes_and_dedupes():
    text = f"mirá https://youtu.be/{VID} y https://www.youtube.com/watch?v={VID}&t=1 ok"
    assert youtube.find_links(text) == [f"https://www.youtube.com/watch?v={VID}"]


def test_links_detect_and_find_all_keep_order():
    sp = "https://open.spotify.com/track/2cGxRwrMyEAp8dEbuZaVv6"
    text = f"https://youtu.be/{VID} {sp} https://music.youtube.com/browse/MPREb_x1"
    assert links.find_all(text) == [
        f"https://www.youtube.com/watch?v={VID}",
        sp,
        "https://music.youtube.com/browse/MPREb_x1",
    ]
    assert links.detect(sp) == "spotify"
    assert links.detect(f"https://youtu.be/{VID}") == "youtube"
    assert links.detect("hola") is None


@pytest.mark.parametrize(
    ("title", "channel", "artists", "song"),
    [
        ("Daft Punk - One More Time (Official Video)", "Daft Punk", ["Daft Punk"], "One More Time"),
        ("Lady Gaga, Bruno Mars - Die With A Smile (Official Music Video)", "Lady Gaga",
         ["Lady Gaga", "Bruno Mars"], "Die With A Smile"),
        ("Soda Stereo – Persiana Americana [Video Oficial]", "SodaStereoVEVO",
         ["Soda Stereo"], "Persiana Americana"),
        ("Bizarrap - Quevedo: Bzrp Music Sessions, Vol. 52 | Official Video", "Bizarrap",
         ["Bizarrap"], "Quevedo: Bzrp Music Sessions, Vol. 52"),
        ("Me at the zoo", "jawed", ["jawed"], "Me at the zoo"),
        ("Aerodynamic", "Daft Punk - Topic", ["Daft Punk"], "Aerodynamic"),
        ("Tema (Remix) (Lyric Video)", "Canal", ["Canal"], "Tema (Remix)"),
    ],
)  # fmt: skip
def test_split_title(title, channel, artists, song):
    assert youtube.split_title(title, channel) == (artists, song)


def test_big_cover_and_thumbs():
    url = "https://yt3.googleusercontent.com/abc=w544-h544-l90-rj"
    assert youtube.big_cover(url) == "https://yt3.googleusercontent.com/abc=w1200-h1200-l90-rj"
    thumbs = artwork.thumb_fallbacks(youtube.video_thumb(VID))
    assert thumbs[0].endswith("/maxresdefault.jpg") and thumbs[-1].endswith("/hqdefault.jpg")
    assert artwork.thumb_fallbacks("https://x/cover.jpg") == ["https://x/cover.jpg"]
    assert "crop=" in " ".join(artwork.square_crop_args())


def _album() -> dict:
    return json.loads((FIXTURES / "ytm_album_discovery.json").read_text(encoding="utf-8"))


def test_tracks_from_album_uses_audio_ids_and_numbers():
    tracks = youtube.tracks_from_album(_album(), ["a1aaaaaaaaa", "a2aaaaaaaaa", "a3aaaaaaaaa"])
    t = tracks[1]
    assert (t.title, t.track_no, t.track_total, t.year) == ("Aerodynamic", 2, 3, "2001")
    assert (t.album, t.album_artist, t.source) == ("Discovery", "Daft Punk", "album")
    assert t.youtube_id == "a2aaaaaaaaa" and t.duration_ms == 213_000
    assert t.cover_url.endswith("=w1200-h1200-l90-rj") and not t.cover_is_thumb


def test_tracks_from_album_keeps_ids_when_audio_list_differs():
    tracks = youtube.tracks_from_album(_album(), ["solo-uno"])
    assert tracks[0].youtube_id == _album()["tracks"][0]["videoId"]


def test_apply_album_finds_number_ignoring_parens():
    t = Track(title="Aerodynamic (Radio Edit)", artists=["Daft Punk"], album="",
              duration_ms=213_000, cover_is_thumb=True)  # fmt: skip
    youtube.apply_album(t, _album())
    assert (t.album, t.year, t.track_no, t.cover_is_thumb) == ("Discovery", "2001", 2, False)


def test_track_from_entry():
    t = youtube.track_from_entry(
        {
            "id": VID,
            "title": "Daft Punk - One More Time (Official Video)",
            "duration": 321,
            "channel": "Daft Punk",
        }  # fmt: skip
    )
    assert (t.artists, t.title, t.duration_ms, t.youtube_id) == (
        ["Daft Punk"], "One More Time", 321_000, VID)  # fmt: skip
    assert t.cover_is_thumb and t.source == "playlist"


def test_same_song_ignores_duration_but_not_versions():
    t = Track(title="Save Your Tears", artists=["The Weeknd"], album="", duration_ms=249_000)
    row = {"title": "Save Your Tears", "artists": [{"name": "The Weeknd"}], "duration_seconds": 215}
    assert youtube.same_song(t, row)
    assert not youtube.same_song(t, {**row, "title": "Save Your Tears (Remix)"})
    assert not youtube.same_song(t, {**row, "artists": [{"name": "Otro"}]})


def test_plan_paths_youtube_album_goes_to_album_folder(tmp_path):
    tracks = youtube.tracks_from_album(_album())
    paths = plan_paths(tmp_path, tracks, "wav")
    assert paths[0] == tmp_path / "Daft Punk" / "Discovery (2001)" / "01 - One More Time.wav"


class _NoMatcher:
    """Si el pipeline intenta buscar en YouTube Music para un link de YouTube, falla."""

    yt = object()

    def good(self, track):
        raise AssertionError("no debería buscar: el link ya dice qué video bajar")


def test_prepare_youtube_track_skips_search(monkeypatch, tmp_path):
    from spoti_dl import pipeline as pl

    p = pl.Pipeline(pl.Options(out_dir=tmp_path))
    p._local.matcher = _NoMatcher()
    monkeypatch.setattr(pl.youtube, "enrich", lambda track, yt: None)
    monkeypatch.setattr(pl, "enrich_from_embed", lambda t: pytest.fail("no es de Spotify"))
    t = youtube.track_from_entry({"id": VID, "title": "A - B", "duration": 10}, source="track")
    res = p.prepare(t)
    assert res.match.video_id == VID and res.match.score == 1.0 and not res.error
    assert res.match.url == f"https://www.youtube.com/watch?v={VID}"
