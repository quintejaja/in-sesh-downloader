"""Modo SoundCloud: links, info de yt-dlp → Track, portadas, pipeline y descarga sin previews."""

import pytest

from spoti_dl import artwork, downloader, links, soundcloud
from spoti_dl.downloader import DownloadError, friendly_error
from spoti_dl.models import Match
from spoti_dl.naming import plan_paths
from spoti_dl.soundcloud import SCKind, SoundCloudError

ART = "https://i1.sndcdn.com/artworks-000030896212-o16m9v"

# Recortes reales de lo que devuelve yt-dlp (extract_info con process=False).
TRACK_INFO = {
    "id": "343609555",
    "title": "The Following",
    "uploader": "80M",
    "artists": ["80M"],
    "duration": 397.175,
    "release_date": "20170926",
    "upload_date": "20170922",
    "genres": ["Dance & EDM"],
    "webpage_url": "https://soundcloud.com/the80m/the-following",
    "thumbnails": [
        {"id": "t500x500", "url": f"{ART}-t500x500.jpg"},
        {"id": "original", "url": f"{ART}-original.png"},
    ],
}
EP_INFO = {
    "title": "The Royal Concept EP",
    "uploader": "The Royal Concept",
    "album": "The Royal Concept EP",
    "album_artist": "The Royal Concept",
    "album_type": "ep",
    "timestamp": 1343433600,  # 2012-07-28: sin procesar no hay upload_date
    "thumbnails": [{"id": "original", "url": "https://i1.sndcdn.com/artworks-ep-original.jpg"}],
}


@pytest.mark.parametrize(
    ("url", "kind", "id_"),
    [
        ("https://soundcloud.com/the80m/the-following", SCKind.TRACK, "the80m/the-following"),
        ("soundcloud.com/the80m/the-following?in=x/sets/y&si=abc", SCKind.TRACK,
         "the80m/the-following"),
        ("https://m.soundcloud.com/the80m/the-following#t=1:00", SCKind.TRACK,
         "the80m/the-following"),
        ("https://soundcloud.com/jaimemf/youtube-dl-test-video-a-y-baw/s-8Pjrp", SCKind.TRACK,
         "jaimemf/youtube-dl-test-video-a-y-baw/s-8Pjrp"),
        ("https://soundcloud.com/leviryan/sets/out-of-spite", SCKind.SET,
         "leviryan/sets/out-of-spite"),
        ("https://soundcloud.com/band/sets/ep/s-tok3n", SCKind.SET, "band/sets/ep/s-tok3n"),
        ("https://soundcloud.com/discover/sets/weekly::flacmatic", SCKind.SET,
         "discover/sets/weekly::flacmatic"),
        ("https://on.soundcloud.com/AbC123xyz", SCKind.SHORT, "AbC123xyz"),
    ],
)  # fmt: skip
def test_parse_url(url, kind, id_):
    link = soundcloud.parse_url(url)
    assert (link.kind, link.id) == (kind, id_)


@pytest.mark.parametrize(
    "url",
    [
        "https://soundcloud.com/the80m",
        "https://soundcloud.com/the80m/likes",
        "https://soundcloud.com/the80m/sets",
        "https://soundcloud.com/the80m/the-following/recommended",
        "https://soundcloud.com/you/library",
        "https://open.spotify.com/track/x",
    ],
)
def test_parse_url_rejects_profiles_and_pages(url):
    with pytest.raises(SoundCloudError):
        soundcloud.parse_url(url)


def test_short_link_url():
    assert soundcloud.parse_url("on.soundcloud.com/Ab1").url == "https://on.soundcloud.com/Ab1"


def test_find_all_mixes_services_and_skips_profiles():
    sp = "https://open.spotify.com/track/2cGxRwrMyEAp8dEbuZaVv6"
    text = (
        "perfil https://soundcloud.com/the80m, tema https://soundcloud.com/the80m/the-following?si=1."
        f" {sp} https://youtu.be/FGBhQbmPwH8 y otra vez soundcloud.com/the80m/the-following"
    )
    assert links.find_all(text) == [
        "https://soundcloud.com/the80m/the-following",
        sp,
        "https://www.youtube.com/watch?v=FGBhQbmPwH8",
    ]
    assert links.detect("https://soundcloud.com/a/b") == "soundcloud"


@pytest.mark.parametrize(
    ("title", "clean"),
    [
        ("Gimme Twice [FREE DOWNLOAD]", "Gimme Twice"),
        ("Tema (Free DL)", "Tema"),
        ("PREMIERE: Artista - Tema", "Artista - Tema"),
        ("Tema *OUT NOW*", "Tema"),
        ("Download (Original Mix)", "Download (Original Mix)"),
    ],
)
def test_clean_title(title, clean):
    assert soundcloud.clean_title(title) == clean


def test_big_cover_square_1080():
    assert soundcloud.big_cover(f"{ART}-original.png") == f"{ART}-t1080x1080.jpg"
    assert artwork.thumb_fallbacks(f"{ART}-t1080x1080.jpg") == [
        f"{ART}-t1080x1080.jpg",
        f"{ART}-t500x500.jpg",
    ]


def test_track_from_info_single():
    t = soundcloud.track_from_info(TRACK_INFO)
    assert (t.artists, t.title, t.album, t.year) == (["80M"], "The Following", "", "2017")
    assert t.duration_ms == 397175 and t.genres == ["Dance & EDM"]
    assert t.cover_url == f"{ART}-t1080x1080.jpg" and not t.cover_is_thumb
    assert t.soundcloud_url == "https://soundcloud.com/the80m/the-following"
    assert t.source == "track" and not t.youtube_id


def test_track_from_info_splits_artist_from_title():
    info = {"title": "Daft Punk - One More Time (Official Audio)", "uploader": "un sello"}
    t = soundcloud.track_from_info(info)
    assert (t.artists, t.title) == (["Daft Punk"], "One More Time")
    t = soundcloud.track_from_info({"title": "Solo título", "uploader": "Uploader"})
    assert (t.artists, t.title) == (["Uploader"], "Solo título")


def test_track_from_album_set_numbered_with_album_cover():
    t = soundcloud.track_from_info(TRACK_INFO, EP_INFO, index=2, total=4)
    assert t.source == "album"
    assert (t.album, t.album_artist, t.track_no, t.track_total) == (
        "The Royal Concept EP",
        "The Royal Concept",
        2,
        4,
    )
    assert t.year == "2012"
    assert t.cover_url == "https://i1.sndcdn.com/artworks-ep-t1080x1080.jpg"


def test_track_from_playlist_set_stays_loose(tmp_path):
    playlist = {**EP_INFO, "album_type": "playlist"}
    t = soundcloud.track_from_info(TRACK_INFO, playlist, index=1, total=9)
    assert (t.source, t.album, t.track_no) == ("playlist", "", 0)
    assert plan_paths(tmp_path, [t], "wav") == [tmp_path / "80M - The Following.wav"]


def test_album_set_goes_to_album_folder(tmp_path):
    t = soundcloud.track_from_info(TRACK_INFO, EP_INFO, index=1, total=4)
    [path] = plan_paths(tmp_path, [t], "flac")
    assert path.parent == tmp_path / "The Royal Concept" / "The Royal Concept EP (2012)"
    assert path.name.startswith("01 - ")


def test_unreadable_set_entry_keeps_slug_name():
    t = soundcloud.track_from_slug("https://soundcloud.com/x/world-on-fire-1", EP_INFO, 3, 4)
    assert t.title == "world on fire 1" and t.track_no == 3
    assert t.soundcloud_url == "https://soundcloud.com/x/world-on-fire-1"


def test_fetch_set_reads_each_track(monkeypatch):
    entries = [{"url": "https://soundcloud.com/a/one"}, {"url": "https://soundcloud.com/a/two"}]

    def fake_extract(url):
        if url.endswith("/sets/ep"):
            return {**EP_INFO, "entries": entries}
        if url.endswith("/two"):
            raise SoundCloudError("No está disponible en tu país")
        return {**TRACK_INFO, "webpage_url": url}

    monkeypatch.setattr(soundcloud, "_extract", fake_extract)
    tracks = soundcloud.fetch_tracks(soundcloud.parse_url("https://soundcloud.com/a/sets/ep"))
    assert [t.track_no for t in tracks] == [1, 2]
    assert tracks[0].title == "The Following" and tracks[1].title == "two"


def test_prepare_soundcloud_skips_search(tmp_path):
    from spoti_dl import pipeline as pl

    class NoMatcher:
        def good(self, track):
            raise AssertionError("no debería buscar")

    p = pl.Pipeline(pl.Options(out_dir=tmp_path))
    p._local.matcher = NoMatcher()
    res = p.prepare(soundcloud.track_from_info(TRACK_INFO))
    assert not res.error and res.match.score == 1.0
    assert res.match.url == "https://soundcloud.com/the80m/the-following"


def test_match_url_prefers_page_url():
    m = Match("x", "t", [], 1.0, "soundcloud", page_url="https://soundcloud.com/a/b")
    assert m.url == "https://soundcloud.com/a/b"
    assert Match("abc", "t", [], 1.0, "song").url == "https://music.youtube.com/watch?v=abc"


def test_soundcloud_download_excludes_previews(monkeypatch, tmp_path):
    """Formato sin previews, sin cookies de YouTube, y si solo hay preview → error claro."""
    seen = {}

    class FakeYDL:
        def __init__(self, opts):
            seen.update(opts)

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def extract_info(self, url, download):
            from yt_dlp.utils import DownloadError as YtDlpError

            raise YtDlpError("ERROR: [soundcloud] 1: Requested format is not available")

    import yt_dlp

    monkeypatch.setattr(yt_dlp, "YoutubeDL", FakeYDL)
    cookies = tmp_path / "cookies.txt"
    m = Match("u", "t", [], 1.0, "soundcloud", page_url="https://soundcloud.com/a/b")
    with pytest.raises(DownloadError) as e:
        downloader.download_audio(m, tmp_path, cookies)
    assert "preview" in seen["format"] and "format_sort" not in seen
    assert "cookiefile" not in seen
    assert "30 segundos" in friendly_error(str(e.value))


def test_friendly_geo_error():
    msg = "ERROR: [soundcloud] 1: This video is not available from your location due to geo"
    assert friendly_error(msg) == "No está disponible en tu país"
