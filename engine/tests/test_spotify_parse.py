import pytest

from spoti_dl.models import LinkKind
from spoti_dl.spotify import SpotifyError, parse_url

ID = "4uLU6hMCjMI75M1A2tKUQC"


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        (f"https://open.spotify.com/track/{ID}", LinkKind.TRACK),
        (f"https://open.spotify.com/track/{ID}?si=abc123", LinkKind.TRACK),
        (f"https://open.spotify.com/intl-es/album/{ID}", LinkKind.ALBUM),
        (f"https://open.spotify.com/intl-pt-br/playlist/{ID}?si=x", LinkKind.PLAYLIST),
        (f"https://open.spotify.com/embed/track/{ID}", LinkKind.TRACK),
        (f"open.spotify.com/album/{ID}", LinkKind.ALBUM),
        (f"spotify:playlist:{ID}", LinkKind.PLAYLIST),
        (f"  spotify:track:{ID}  ", LinkKind.TRACK),
    ],
)
def test_parse_url_ok(text, kind):
    link = parse_url(text)
    assert link.kind is kind
    assert link.id == ID
    assert link.url == f"https://open.spotify.com/{kind}/{ID}"


@pytest.mark.parametrize(
    "text",
    [
        "https://youtube.com/watch?v=abc",
        f"https://open.spotify.com/artist/{ID}",
        "https://open.spotify.com/track/short",
        "",
    ],
)
def test_parse_url_invalid(text):
    with pytest.raises(SpotifyError):
        parse_url(text)


def test_find_links_in_messy_text():
    from spoti_dl.spotify import find_links

    text = (
        f"mirá esto https://open.spotify.com/intl-es/track/{ID}?si=abc&utm=x y este álbum\n"
        f"open.spotify.com/album/{ID} también spotify:playlist:{ID} "
        f"y repetido https://open.spotify.com/track/{ID}"
    )
    assert find_links(text) == [
        f"https://open.spotify.com/track/{ID}",
        f"https://open.spotify.com/album/{ID}",
        f"https://open.spotify.com/playlist/{ID}",
    ]
    assert find_links("") == []
    assert find_links("https://youtube.com/watch?v=x") == []
