from spoti_dl.matcher import MIN_SCORE, normalize, score_candidate
from spoti_dl.models import Match


def m(title, artists, dur, kind="song"):
    return Match(video_id="x", title=title, artists=artists, duration_s=dur, result_type=kind)


def test_normalize():
    assert normalize("Persiana Americana (Official Video)") == "persiana americana"
    assert normalize("Canción feat. Alguien") == "cancion"


def test_exact_match_scores_high(track):
    assert score_candidate(track, m("Persiana Americana", ["Soda Stereo"], 287)) >= 0.95


def test_duration_off_lowers_score(track):
    good = score_candidate(track, m("Persiana Americana", ["Soda Stereo"], 288))
    bad = score_candidate(track, m("Persiana Americana", ["Soda Stereo"], 340))
    assert good > bad


def test_live_version_penalized(track):
    studio = score_candidate(track, m("Persiana Americana", ["Soda Stereo"], 287))
    live = score_candidate(track, m("Persiana Americana (En Vivo)", ["Soda Stereo"], 290))
    assert studio - live >= 0.2


def test_artist_in_video_title(track):
    s = score_candidate(
        track, m("Soda Stereo - Persiana Americana", ["SodaStereoVEVO"], 287, "video")
    )
    assert s >= MIN_SCORE


def test_wrong_song_below_threshold(track):
    assert score_candidate(track, m("De Música Ligera", ["Soda Stereo"], 213)) < MIN_SCORE
